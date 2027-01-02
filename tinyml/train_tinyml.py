#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations
"""
Nuada TinyML - End-to-End Training & INT8 Quantization Pipeline
Author: Nuri Ziya Kırtepe
Project: Nuada Bionic Hand Movement Estimation via TinyML

Bu script:
1. Veri setini yükler (CSV formatında gerçek kayıtlar veya --mock bayrağıyla sentetik veriler).
2. 200 ms sliding window ve 19 feature'lı evrensel vektör çıkarımını uygular.
3. 1D-CNN veya Deep MLP modelini eğitir.
4. Test seti üzerinde Accuracy ve Sınıflandırma Metriklerini hesaplar.
5. Modeli TFLite INT8 Post-Training Quantization (PTQ) ile sıkıştırır.
6. ESP32-S3 C/C++ firmware için doğrudan kullanılabilir 'model_data.h' C header dosyasını üretir.

Kullanım Örnekleri:
    # Sentetik veri ile test ve C başlığı üretme:
    python3 train_tinyml.py --mock --model_type mlp --epochs 25 --quantize --output_header model_data.h

    # Gerçek veri klasörü ile eğitme:
    python3 train_tinyml.py --dataset_dir ../data/deneme/ --model_type cnn --epochs 40 --quantize
"""

import os
import sys
import math
import random
import argparse
from typing import List, Tuple, Any

# Nuada modülleri
from features import extract_window_features, generate_sliding_windows, remove_mains

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False
    np = None

try:
    import tensorflow as tf
    from models import build_1d_cnn, build_deep_mlp
    HAS_TF = True
except ImportError:
    HAS_TF = False
    tf = None


# Sıra record_live_emg.py, hil_replay_esp32.py ve çipteki modellerle aynı olmalı.
GESTURE_CLASSES = {
    0: "REST (Dinlenme)",
    1: "FIST (Yumruk - FDS)",
    2: "OPEN/EXT (El Acik - ED)",
    3: "PINCH/FLEX (Cimbiz - FPL)",
    4: "POINT/DEV (Isaret - EPL)"
}


# ==============================================================================
# 1. SENTETİK (MOCK) VE GERÇEK VERİ YÜKLEYİCİ
# ==============================================================================

def generate_mock_dataset(num_samples_per_class: int = 150) -> Tuple[Any, Any, Any]:
    """
    Donanım hazır olmadan veya test amacıyla fizyolojik kas aktivasyonlarına
    uygun sentetik 4-kanallı EMG ve 3-eksenli IMU verisi üretir.

    Fizyolojik Kas Dağılımı:
    - Kanal 1: FDS (Flexor Digitorum Superficialis - Yumruk / Parmak Bükme)
    - Kanal 2: ED  (Extensor Digitorum - El Açma)
    - Kanal 3: FPL (Flexor Pollicis Longus - Başparmak / Cımbız)
    - Kanal 4: EPL (Extensor Pollicis Longus - İşaret / Başparmak Açma)
    """
    if not HAS_NUMPY:
        raise RuntimeError("NumPy kütüphanesi yüklü olmalıdır.")

    print(f"[MOCK] 5 sınıf için toplam {num_samples_per_class * 5} sentetik pencere üretiliyor...")
    x_emg_list = []
    x_imu_list = []
    y_list = []

    # 100 Hz'de 200 ms = 20 örnek
    window_len = 20

    for label in range(5):
        for _ in range(num_samples_per_class):
            emg_window = np.zeros((window_len, 4), dtype=np.float32)
            # Taban gürültüsü (0.05 - 0.15 V zarf seviyesi)
            emg_window += np.random.uniform(0.05, 0.15, (window_len, 4))

            # IMU baz değerleri (Yatay kol: ax~0.0, ay~0.0, az~1.0)
            imu_window = np.zeros((window_len, 3), dtype=np.float32)
            imu_window[:, 0] = np.random.normal(0.0, 0.05, window_len)
            imu_window[:, 1] = np.random.normal(0.0, 0.05, window_len)
            imu_window[:, 2] = np.random.normal(0.98, 0.03, window_len)

            if label == 0:  # REST
                pass
            elif label == 1:  # FIST -> CH1 (FDS) ve CH3 (FPL) yüksek
                emg_window[:, 0] += np.random.uniform(1.2, 2.5, window_len)
                emg_window[:, 2] += np.random.uniform(0.6, 1.4, window_len)
            elif label == 2:  # OPEN -> CH2 (ED) yüksek
                emg_window[:, 1] += np.random.uniform(1.3, 2.6, window_len)
                emg_window[:, 3] += np.random.uniform(0.4, 0.9, window_len)
            elif label == 3:  # PINCH -> CH3 (FPL) baskın, CH1 orta
                emg_window[:, 2] += np.random.uniform(1.4, 2.4, window_len)
                emg_window[:, 0] += np.random.uniform(0.3, 0.8, window_len)
            elif label == 4:  # POINT -> CH2 (ED) ve CH4 (EPL) yüksek
                emg_window[:, 1] += np.random.uniform(0.8, 1.8, window_len)
                emg_window[:, 3] += np.random.uniform(1.2, 2.2, window_len)

            x_emg_list.append(emg_window)
            x_imu_list.append(imu_window)
            y_list.append(label)

    x_emg = np.array(x_emg_list, dtype=np.float32)
    x_imu = np.array(x_imu_list, dtype=np.float32)
    y = np.array(y_list, dtype=np.int32)
    subjects = np.array(["mock"] * len(y))
    return x_emg, x_imu, y, subjects


def load_csv_dataset(dataset_dir: str, max_files: int = 1000, notch: bool = False) -> Tuple[Any, Any, Any, Any]:
    """
    data/ klasöründeki CSV veya TXT (UCI formatı) kayıtlarını okur ve pencerelere ayırır.
    notch=True: 1000 Hz NUADA kayıtlarına pencerelemeden önce 50 Hz filtresi uygular.
    Etiketsiz veya geçersiz etiketli dosyalar [ATLANDI] uyarısıyla geçilir; sayıları sonda yazılır.
    """
    if not HAS_NUMPY:
        raise RuntimeError("NumPy kütüphanesi gereklidir.")

    import glob
    import pandas as pd

    # Hem .csv hem .txt dosyalarını ara ve alfabetik sırala
    all_files = sorted(glob.glob(os.path.join(dataset_dir, "**/*.csv"), recursive=True) + \
                       glob.glob(os.path.join(dataset_dir, "**/*.txt"), recursive=True))
    from pathlib import Path
    root = Path(dataset_dir).resolve()
    files = []
    skipped = 0

    def skip(path, reason):
        nonlocal skipped
        skipped += 1
        print(f"[ATLANDI] {reason}: {path}")

    for f in all_files:
        if "temp_repo" in f or "readme" in f.lower():
            continue
        # Explicitly pointing at pilot / public_emg / deneme folders still works.
        parts = Path(f).resolve().relative_to(root).parts
        if len(parts) > 1 and (
            (root / parts[0] / "PILOT.md").is_file()
            or parts[0] in ("public_emg", "deneme")
            or parts[0].startswith("pilot_")
        ):
            continue
        if "unlabeled" in os.path.basename(f).lower():
            skip(f, "etiketsiz kayıt")
            continue
        files.append(f)
    files = files[:max_files]
    if not files:
        raise FileNotFoundError(f"{dataset_dir}: Pilot dışı kayıt yok. Pilot için doğrudan data/s01 seçin.")

    print(f"[DATA] {len(files)} adet veri dosyası işleniyor (Hızlı eğitim için sınır: {max_files})...")
    all_emg_windows = []
    all_imu_windows = []
    all_labels = []
    all_subjects = []
    loaded = 0

    def count_loaded(path, n_before):
        nonlocal loaded
        if len(all_emg_windows) > n_before:
            loaded += 1
        else:
            skip(path, "pencere çıkmadı (kayıt çok kısa veya geçerli etiket yok)")

    for fpath in files:
        n_before = len(all_emg_windows)
        try:
            # Hem virgülle hem tab/boşlukla ayrılmış dosyaları otomatik tanı
            df = pd.read_csv(fpath, sep=r'[\s,]+', engine='python')
        except Exception as e:
            skip(fpath, f"dosya okunamadı ({type(e).__name__})")
            continue
        if df.empty:
            skip(fpath, "dosyada veri satırı yok")
            continue

        # NUADA: session and gesture folders are not participant IDs.
        if "subject" in df.columns:
            ids = df["subject"].dropna().unique()
            if len(ids) != 1:
                raise ValueError(f"Invalid subject column: {fpath}")
            subject_id = str(ids[0])
        else:
            subject_id = os.path.basename(os.path.dirname(fpath))

        # Sütun kontrolü: Guided Nuada CSV'lerinde raw ADC + kalibreli ax_g/ay_g/az_g tercih edilir
        # (esp32s3_hil_benchmark ile aynı ölçek).
        has_raw_emg = {"emg1_raw", "emg2_raw", "emg3_raw", "emg4_raw"}.issubset(df.columns)
        if has_raw_emg:
            emg_cols = ["emg1_raw", "emg2_raw", "emg3_raw", "emg4_raw"]
        else:
            emg_cols = [c for c in df.columns if any(k in c.lower() for k in ["emg", "ch", "channel"])][:4]

        if {"ax_g", "ay_g", "az_g"}.issubset(df.columns):
            imu_cols = ["ax_g", "ay_g", "az_g"]
        else:
            imu_cols = [c for c in df.columns if any(k in c.lower() for k in ["ax", "ay", "az", "acc"])][:3]

        label_cols = [c for c in df.columns if any(k in c.lower() for k in ["label", "class", "target"])]

        if not emg_cols or not label_cols:
            skip(fpath, "EMG veya etiket sütunu yok")
            continue

        raw_emg = df[emg_cols].values
        # Otomatik voltaj ölçekleme: yalnızca ham ADC olmayan eski/V-ölçekli dosyalarda
        if not has_raw_emg and np.max(np.abs(raw_emg)) < 0.05:
            raw_emg = raw_emg * 1000.0

        raw_imu = df[imu_cols].values if len(imu_cols) == 3 else np.zeros((len(df), 3), dtype=np.float32)
        raw_labels = df[label_cols[0]].values

        if {"gesture_label", "esp_time_ms", "subject"}.issubset(df.columns):
            # Guided 1 kHz recordings: 200 ms windows, 50 ms stride.
            # Tüm 200 örnek korunur: 10 ms ortalama EMG'nin 50 Hz üstünü siler ve
            # esp32s3_hil_benchmark'ın cihazda hesapladığı feature'larla uyuşmaz.
            labels = {"rest": 0, "fist": 1, "open_hand": 2, "pinch": 3, "point": 4}
            gesture = raw_labels[0]
            if gesture not in labels:
                skip(fpath, f"geçersiz gesture_label '{gesture}'")
                continue
            if not np.all(raw_labels == gesture):
                skip(fpath, "dosyada birden fazla gesture_label var")
                continue
            if notch:
                raw_emg = remove_mains(raw_emg)
            for i in range(0, len(df) - 199, 50):
                all_emg_windows.append(raw_emg[i:i+200])
                all_imu_windows.append(raw_imu[i:i+200])
                all_labels.append(labels[gesture])
                all_subjects.append(subject_id)
            count_loaded(fpath, n_before)
            continue

        # UCI sEMG Benchmark tespiti ve doğru sınıf eşlemesi:
        # UCI formatında: 0=İşaretsiz/geçiş, 1=Dinlenme, 2=Yumruk, 3=Bilek Flexion, 4=Bilek Extension, 5=Radyal Sapma
        unique_lbls = set(np.unique(raw_labels))
        is_uci = (unique_lbls.intersection({5, 6, 7}) != set()) or (0 in unique_lbls and 1 in unique_lbls and 2 in unique_lbls and len(df) > 10000)

        if is_uci:
            # UCI verisi 1000 Hz'dir. 5'te 1 oranında alt-örnekleme (downsampling) ile 200 Hz'e indirilir.
            raw_emg = raw_emg[::5]
            raw_labels = raw_labels[::5]
            raw_imu = raw_imu[::5]
            uci_map = {1: 0, 2: 1, 3: 3, 4: 2, 5: 4}  # Flexion -> PINCH/FLEX, Extension -> OPEN/EXT

            # 20 örnek pencere (100 ms @ 200 Hz), 8 örnek kayma adımı (40 ms)
            for i in range(0, len(raw_emg) - 20, 8):
                c = int(raw_labels[i + 10])
                if c in uci_map:
                    all_emg_windows.append(raw_emg[i:i + 20])
                    all_imu_windows.append(raw_imu[i:i + 20])
                    all_labels.append(uci_map[c])
                    all_subjects.append(subject_id)
        else:
            # Standart Nuada 100 Hz kayıt formatı (20 örnek = 200 ms)
            for i in range(0, len(raw_emg) - 20, 10):
                lbl = int(raw_labels[i + 10])
                if lbl in [0, 1, 2, 3, 4]:
                    all_emg_windows.append(raw_emg[i:i + 20])
                    all_imu_windows.append(raw_imu[i:i + 20])
                    all_labels.append(lbl)
                    all_subjects.append(subject_id)
        count_loaded(fpath, n_before)

    print(f"[DATA] Özet: {loaded} dosya yüklendi, {skipped} dosya atlandı.")

    if not all_emg_windows:
        raise ValueError(f"'{dataset_dir}' içindeki dosyalardan geçerli veri penceresi çıkarılamadı!")

    return np.array(all_emg_windows, dtype=np.float32), np.array(all_imu_windows, dtype=np.float32), np.array(all_labels, dtype=np.int32), np.array(all_subjects)


# ==============================================================================
# 2. INT8 QUANTIZATION VE C HEADER ÜRETİMİ
# ==============================================================================

def export_c_header(tflite_bytes: bytes, output_path: str, model_name: str = "nuada_model",
                    feat_mean=None, feat_std=None):
    """
    .tflite ikili model baytlarını C/C++ uyumlu 'model_data.h' header dosyasına dönüştürür.
    feat_mean / feat_std verilirse (MLP), cihazın girdiyi eğitimdekiyle aynı şekilde
    normalize edebilmesi için Z-score parametreleri de header'a yazılır:
        x_norm[i] = (x[i] - g_<model>_feat_mean[i]) / g_<model>_feat_std[i]
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    hex_lines = []
    line_bytes = []
    for i, byte in enumerate(tflite_bytes):
        line_bytes.append(f"0x{byte:02x}")
        if (i + 1) % 12 == 0:
            hex_lines.append("  " + ", ".join(line_bytes) + ",")
            line_bytes = []
    if line_bytes:
        hex_lines.append("  " + ", ".join(line_bytes))

    norm_block = ""
    if feat_mean is not None and feat_std is not None:
        fmt = lambda arr: ", ".join(f"{float(v)!r}f" for v in arr)
        n = len(feat_mean)
        norm_block = (
            f"\n// Z-score normalizasyonu (yalnizca egitim verisinden hesaplandi)\n"
            f"const float g_{model_name}_feat_mean[{n}] = {{ {fmt(feat_mean)} }};\n"
            f"const float g_{model_name}_feat_std[{n}] = {{ {fmt(feat_std)} }};\n")

    header_content = f"""// Bu dosya train_tinyml.py tarafindan otomatik olarak uretilmistir.
// Model: {model_name}
// Boyut: {len(tflite_bytes)} bayt

#ifndef {model_name.upper()}_DATA_H_
#define {model_name.upper()}_DATA_H_

#include <stdint.h>

#ifdef __cplusplus
extern "C" {{
#endif

alignas(16) const unsigned char g_{model_name}_data[] = {{
{chr(10).join(hex_lines)}
}};

const unsigned int g_{model_name}_len = {len(tflite_bytes)};
{norm_block}
#ifdef __cplusplus
}}
#endif

#endif  // {model_name.upper()}_DATA_H_
"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(header_content)
    print(f"[OK] C header dosyasi basariyla olusturuldu: {output_path} ({len(tflite_bytes)} bayt)")


# ==============================================================================
# 3. ANA EĞİTİM VE ÇALIŞTIRMA BORU HATTI
# ==============================================================================

def run_pipeline(args):
    if not HAS_TF or not HAS_NUMPY:
        print("\n" + "="*70)
        print("  [BILGI] Gerekli Python kutuphaneleri (numpy, tensorflow) henuz yuklu degil!")
        print("="*70)
        print("  train_tinyml.py model eğitimi ve INT8 quantization")
        print("  yapmak icin TensorFlow ve NumPy kutuphanelerine ihtiyac duyar.")
        print("\n  Cozum (Sanal ortami kurun veya aktif edin):")
        print("    cd /home/zia/Documents/school/graduation-project/nuada/nuada-bionic-hand-tinyml/tinyml")
        print("    python3 -m venv venv")
        print("    source venv/bin/activate")
        print("    pip install -r requirements.txt")
        print("    python3 train_tinyml.py --mock --model_type mlp --epochs 15 --quantize --output_header model_data.h")
        print("="*70 + "\n")
        sys.exit(1)

    print("==================================================================")
    print("      NUADA TINYML MODEL EĞİTİM & INT8 QUANTIZATION HATTI         ")
    print("==================================================================")
    print(f"Model Tipi     : {args.model_type.upper()}")
    print(f"Epok Sayısı    : {args.epochs}")
    print(f"Batch Boyutu   : {args.batch_size}")
    print(f"Quantization   : {'Aktif (INT8 PTQ)' if args.quantize else 'Devre Dışı (Float32)'}")
    print(f"Seed           : {args.seed}")

    # Tekrarlanabilirlik: ağırlık başlatma, dropout ve karıştırma aynı seed ile sabitlenir
    tf.keras.utils.set_random_seed(args.seed)

    # 1. Veri Yükleme
    if args.mock or not args.dataset_dir:
        x_emg, x_imu, y, subjects = generate_mock_dataset(num_samples_per_class=args.samples_per_class)
    else:
        x_emg, x_imu, y, subjects = load_csv_dataset(args.dataset_dir, max_files=args.max_files, notch=args.notch)

    unique, counts = np.unique(y, return_counts=True)
    dist_str = ", ".join([f"{GESTURE_CLASSES.get(u, str(u)).split(' ')[0]}: {c}" for u, c in zip(unique, counts)])
    print(f"[VERI] Toplam Pencere Sayısı: {len(y)} ({dist_str})")

    # 2. Model Tipine Göre Giriş Matrisi Hazırlığı
    if args.model_type == "mlp":
        print("[ISLEM] 19 elemanlı evrensel feature vektörleri çıkarılıyor...")
        feat_list = []
        for i in range(len(x_emg)):
            feats = extract_window_features(x_emg[i], x_imu[i])
            feat_list.append(feats)
        X = np.array(feat_list, dtype=np.float32)
        # Z-score normalizasyonu train/test ayrımından SONRA, yalnızca eğitim verisiyle yapılır
        # (aşağıda). Tüm veriyle yapmak test deneğinin istatistiklerini eğitime sızdırır.
        print(f"[ISLEM] MLP Giriş Boyutu: {X.shape}")
        model = build_deep_mlp(input_dim=19, num_classes=5)
    else:  # cnn
        X = x_emg  # (N, 200, 4) NUADA 1 kHz; (N, 20, 4) UCI ve mock
        print(f"[ISLEM] 1D-CNN Giriş Boyutu: {X.shape}")
        model = build_1d_cnn(input_shape=X.shape[1:], num_classes=5)

    # 3. Train / Test Ayrımı
    if args.split_strategy == "loso":
        uniq_subjs = set(subjects.tolist())
        raw_t = str(args.test_subject)
        if raw_t in uniq_subjs:
            target_subj = raw_t
        elif raw_t.zfill(2) in uniq_subjs:
            target_subj = raw_t.zfill(2)
        elif f"s{raw_t.zfill(2)}" in uniq_subjs:
            target_subj = f"s{raw_t.zfill(2)}"
        else:
            target_subj = raw_t.zfill(2)
        test_idx = np.where(subjects == target_subj)[0]
        train_idx = np.where(subjects != target_subj)[0]

        if len(test_idx) == 0:
            sys.exit(f"[HATA] Test deneği '{target_subj}' bulunamadı (mevcut: {sorted(uniq_subjs)}). --test_subject ile seçin.")
        if len(train_idx) == 0:
            sys.exit(f"[HATA] LOSO için en az 2 denek gerekir (bulunan: {sorted(uniq_subjs)}).")
        print(f"[SPLIT] LOSO (Leave-One-Subject-Out) Çapraz Doğrulama:")
        print(f"        -> Test Deneği (Dışarıda Bırakılan) : Subject {target_subj} ({len(test_idx)} test penceresi)")
        print(f"        -> Eğitim Denekleri                  : {len(set(subjects[train_idx]))} denek ({len(train_idx)} eğitim penceresi)")
    else:
        # Rastgele pencere bazlı %80 Eğitim, %20 Test
        indices = np.arange(len(y))
        np.random.seed(42)
        np.random.shuffle(indices)
        split_idx = int(0.8 * len(y))
        train_idx, test_idx = indices[:split_idx], indices[split_idx:]
        print(f"[SPLIT] Rastgele Ayrım: %80 Eğitim ({len(train_idx)} pencere) / %20 Test ({len(test_idx)} pencere)")

    # Doğrulama (validation) kümesi: EarlyStopping test verisine bakmamalı, yoksa test sonucu
    # model seçimine sızar. Doğrulama kümesi eğitim tarafından ayrılır:
    #   - LOSO  : eğitim deneklerinden biri (testteki gibi "hiç görülmemiş kişi" koşulu)
    #   - random: eğitim pencerelerinin %10'u
    train_subjects = sorted(set(subjects[train_idx].tolist()))
    if args.split_strategy == "loso" and len(train_subjects) >= 2 and len(test_idx) and \
            set(subjects[test_idx].tolist()) != set(train_subjects):
        val_subject = train_subjects[-1]
        val_mask = subjects[train_idx] == val_subject
        val_idx, fit_idx = train_idx[val_mask], train_idx[~val_mask]
        print(f"[SPLIT] Doğrulama (EarlyStopping) Deneği     : Subject {val_subject} ({len(val_idx)} pencere)")
    else:
        rng = np.random.RandomState(args.seed)
        perm = rng.permutation(train_idx)
        n_val = max(1, int(0.1 * len(perm)))
        val_idx, fit_idx = perm[:n_val], perm[n_val:]
        print(f"[SPLIT] Doğrulama (EarlyStopping): eğitimin %10'u ({len(val_idx)} pencere)")

    X_train, y_train = X[fit_idx], y[fit_idx]
    X_val, y_val = X[val_idx], y[val_idx]
    X_test, y_test = X[test_idx], y[test_idx]

    feat_mean = feat_std = None
    if args.model_type == "mlp":
        # Z-score parametreleri SADECE eğitim (fit) kümesinden; val/test aynı parametrelerle dönüştürülür
        feat_mean = X_train.mean(axis=0)
        feat_std = X_train.std(axis=0) + 1e-7
        X_train = (X_train - feat_mean) / feat_std
        X_val = (X_val - feat_mean) / feat_std
        X_test = (X_test - feat_mean) / feat_std
        print("[ISLEM] Z-Score normalizasyonu yalnızca eğitim verisiyle hesaplandı")

    # Veri Çoğaltma ve Gürültü Enjeksiyonu (Data Augmentation / Noise Robustness):
    # Gerçek dünya elektrot temassızlığı ve termal gürültüye karşı modeli dayanıklı kılmak için
    # sadece eğitim setine kontrollü Gauss beyaz gürültüsü eklenir (test seti saf bırakılır):
    if args.add_noise:
        noise = np.random.normal(0.0, args.noise_level, X_train.shape).astype(np.float32)
        X_train = X_train + noise
        print(f"[AUGMENT] Egitim setine yapay Gauss gurultusu eklendi (Noise robustness / data augmentation, std: {args.noise_level})")

    # 4. Eğitim
    print("\n--- Model Eğitimi Başlıyor ---")
    callbacks = [
        tf.keras.callbacks.EarlyStopping(
            monitor="val_loss",
            patience=8,
            restore_best_weights=True
        )
    ]
    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=args.epochs,
        batch_size=args.batch_size,
        callbacks=callbacks,
        verbose=1
    )

    # 5. Evaluation
    test_loss, test_acc = model.evaluate(X_test, y_test, verbose=0)
    print("\n==================================================================")
    print(f"EĞİTİM TAMAMLANDI -> Test Accuracy: %{test_acc * 100:.2f} | Test Loss: {test_loss:.4f}")
    print("==================================================================")

    # 6. Classification Report & Confusion Matrix
    y_pred_probs = model.predict(X_test, verbose=0)
    y_pred = np.argmax(y_pred_probs, axis=1)

    try:
        from sklearn.metrics import classification_report, confusion_matrix
        target_names = [GESTURE_CLASSES[i] for i in range(5)]
        print("\nClassification Report (Precision / Recall / F1-Score):")
        print(classification_report(y_test, y_pred, target_names=target_names))
        print("Confusion Matrix:")
        print(confusion_matrix(y_test, y_pred))
    except ImportError:
        pass

    # 7. TFLite & INT8 Quantization
    if args.quantize:
        print("\n--- INT8 Post-Training Quantization (PTQ) Uygulanıyor ---")
        converter = tf.lite.TFLiteConverter.from_keras_model(model)
        converter.optimizations = [tf.lite.Optimize.DEFAULT]

        def representative_data_gen():
            for i in range(min(100, len(X_train))):
                sample = np.expand_dims(X_train[i], axis=0).astype(np.float32)
                yield [sample]

        converter.representative_dataset = representative_data_gen
        converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
        converter.inference_input_type = tf.int8
        converter.inference_output_type = tf.int8

        tflite_model = converter.convert()
        tflite_path = f"nuada_{args.model_type}_int8.tflite"
        with open(tflite_path, "wb") as f:
            f.write(tflite_model)
        print(f"[OK] Quantized INT8 TFLite Modeli Kaydedildi: {tflite_path} ({len(tflite_model)} bayt)")

        # Cihazda çalışacak INT8 modelin test doğruluğu (float Keras modelinden farklı olabilir)
        interp = tf.lite.Interpreter(model_content=tflite_model)
        interp.allocate_tensors()
        inp, out = interp.get_input_details()[0], interp.get_output_details()[0]
        in_scale, in_zero = inp["quantization"]
        y_pred_q = []
        for i in range(len(X_test)):
            xq = np.round(X_test[i] / in_scale + in_zero)
            xq = np.clip(xq, -128, 127).astype(np.int8)[None, ...]
            interp.set_tensor(inp["index"], xq)
            interp.invoke()
            y_pred_q.append(int(np.argmax(interp.get_tensor(out["index"])[0])))
        y_pred_q = np.array(y_pred_q)
        acc_q = float(np.mean(y_pred_q == y_test))
        print(f"INT8 TFLITE -> Test Accuracy: %{acc_q * 100:.2f} (float Keras: %{test_acc * 100:.2f})")
        try:
            from sklearn.metrics import classification_report
            print("\nINT8 Classification Report:")
            print(classification_report(y_test, y_pred_q, labels=list(range(5)),
                                        target_names=[GESTURE_CLASSES[i] for i in range(5)], zero_division=0))
        except ImportError:
            pass

        # C Header Yazma
        if args.output_header:
            export_c_header(tflite_model, args.output_header, model_name=f"nuada_{args.model_type}",
                            feat_mean=feat_mean, feat_std=feat_std)
    else:
        # Standart Float32 TFLite
        converter = tf.lite.TFLiteConverter.from_keras_model(model)
        tflite_model = converter.convert()
        tflite_path = f"nuada_{args.model_type}_fp32.tflite"
        with open(tflite_path, "wb") as f:
            f.write(tflite_model)
        print(f"[OK] Standart Float32 TFLite Modeli Kaydedildi: {tflite_path} ({len(tflite_model)} bayt)")
        if args.output_header:
            export_c_header(tflite_model, args.output_header, model_name=f"nuada_{args.model_type}",
                            feat_mean=feat_mean, feat_std=feat_std)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Nuada TinyML Training & INT8 Quantization Pipeline",
        formatter_class=lambda prog: argparse.HelpFormatter(prog, max_help_position=32),
    )
    parser.add_argument("--model_type", type=str, choices=["mlp", "cnn"], default="mlp", metavar="TYPE",
                        help="Model mimarisi: 'mlp' (19 feature) veya 'cnn' (1D-CNN)")
    parser.add_argument("--dataset_dir", type=str, default="", metavar="DIR",
                        help="CSV veri setinin bulunduğu klasör yolu")
    parser.add_argument("--max_files", type=int, default=1000, metavar="N",
                        help="Okunacak en fazla dosya sayısı (varsayılan: 1000)")
    parser.add_argument("--notch", action="store_true",
                        help="NUADA kayıtlarına 50 Hz filtresi uygula (firmware'de henüz yok)")
    parser.add_argument("--epochs", type=int, default=25, metavar="N",
                        help="Eğitim epok sayısı")
    parser.add_argument("--batch_size", type=int, default=32, metavar="N",
                        help="Batch boyutu")
    parser.add_argument("--quantize", action="store_true", default=True,
                        help="INT8 Post-Training Quantization uygula")
    parser.add_argument("--output_header", type=str, default="model_data.h", metavar="FILE",
                        help="Üretilecek C header dosyasının yolu")
    parser.add_argument("--mock", action="store_true", default=False,
                        help="Gerçek veri yoksa sentetik fizyolojik veri üret")
    parser.add_argument("--samples_per_class", type=int, default=150, metavar="N",
                        help="Mock modunda sınıf başına pencere sayısı")
    parser.add_argument("--seed", type=int, default=42, metavar="N",
                        help="Rastgelelik tohumu (ağırlık başlatma, dropout, doğrulama ayrımı)")
    parser.add_argument("--split_strategy", type=str, choices=["random", "loso"], default="random", metavar="STRAT",
                        help="Veri ayırma: 'random' (%%80/%%20) veya 'loso' (LOSO)")
    parser.add_argument("--test_subject", type=str, default="01", metavar="ID",
                        help="LOSO için test denek ID'si (ör. '01', '02')")
    parser.add_argument("--add_noise", action="store_true", default=False,
                        help="Eğitim setine Gauss gürültüsü ekle (Noise Robustness)")
    parser.add_argument("--noise_level", type=float, default=0.05, metavar="STD",
                        help="Eklenen gürültünün standart sapması (varsayılan: 0.05)")

    cli_args = parser.parse_args()
    run_pipeline(cli_args)
