#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nuada - Klasik Makine Öğrenmesi Eğitim Hattı (SVM / Random Forest / Shallow MLP)
Author: Evrim Doğa Solmaz
Project: Nuada Bionic Hand Movement Estimation via TinyML

Bu betik, görev dağılımında Evrim'e ait olan "Sayısal Sinyal İşleme Hattı"nın
offline (Python) kısmıdır:

1. Veriyi yükler (train_tinyml.py ile aynı yükleyici: UCI .txt veya Nuada .csv, ya da --mock).
2. Her 200 ms pencereden öznitelik vektörü çıkarır:
     - universal : features.py'deki 19'lu vektör (MAV, RMS, VAR, MFD x 4 kanal + IMU ortalama x 3)
                   -> Ziya'nın Deep MLP'si ile birebir aynı girdi, adil karşılaştırma için varsayılan.
     - hudgins   : Klasik Hudgins seti (MAV, WL, ZC, SSC x 4 kanal + IMU ortalama x 3)
                   -> Ham AC sinyal (UCI) üzerinde literatür karşılaştırması için.
                   Not: TL084 envelope çıkışında ZC ve SSC neredeyse hep 0'dır.
3. Z-score normalizasyonunu SADECE eğitim setine fit eder (test sızıntısı yok).
4. SVM, Random Forest ve tek gizli katmanlı (shallow) MLP modellerini eğitir ve karşılaştırır.
5. Accuracy, macro F1, sınıf bazlı rapor ve confusion matrix üretir.
6. (--analyze) PCA açıklanan varyans ve öznitelik önem (RF impurity + permutation) analizi yapar.
7. (--export_c) ESP32-S3 için C header'ları üretir:
     - SVM : Kendi üreticimiz (support vector + one-vs-one oylama, scaler gömülü).
             emlearn SVM desteklemez.
     - MLP : Kendi üreticimiz (ReLU dense katmanlar, scaler gömülü). emlearn'ün MLP
             dönüştürücüsü Python içinde C derleyicisi istediği için kullanılmadı.
     - RF  : emlearn (dtype=float) + nuada_scaler.h (Z-score parametreleri).
     Üç model de gcc ile derlenip sklearn tahminleriyle birebir eşleştiği doğrulanmıştır.

Kullanım örnekleri:
    # Sentetik veri ile hızlı test
    python train_classical.py --mock --models svm rf mlp --analyze --export_c

    # UCI veri seti, tüm denekler için LOSO
    python train_classical.py --dataset_dir ../data/public_emg/ --split_strategy loso_all

    # Hiperparametre araması (GridSearchCV) ile
    python train_classical.py --dataset_dir ../data/public_emg/ --tune --export_c
"""
from __future__ import annotations

import os
import sys
import json
import time
import argparse
from typing import Dict, List, Tuple, Any

import numpy as np

# Betik hangi klasörden çalıştırılırsa çalıştırılsın (Colab dahil) yanındaki modülleri bulsun
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from features import extract_window_features, extract_log_features  # noqa: E402
from train_tinyml import generate_mock_dataset, load_csv_dataset, GESTURE_CLASSES  # noqa: E402

try:
    from sklearn.svm import SVC
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import Pipeline
    from sklearn.model_selection import GridSearchCV, StratifiedKFold, GroupKFold, train_test_split
    from sklearn.metrics import accuracy_score, f1_score, classification_report, confusion_matrix
except ImportError:
    print("[HATA] scikit-learn yüklü değil. Kurulum: pip install -r requirements.txt")
    sys.exit(1)


CLASS_NAMES = [GESTURE_CLASSES[i] for i in range(5)]
CH_NAMES = ["CH1", "CH2", "CH3", "CH4"]


# ==============================================================================
# 1. ÖZNİTELİK ÇIKARIMI
# ==============================================================================

def _hudgins_channel(x: np.ndarray, thr: float) -> List[float]:
    """Tek kanal için Hudgins öznitelikleri: MAV, WL, ZC, SSC."""
    d = np.diff(x)
    mav = float(np.mean(np.abs(x)))
    wl = float(np.sum(np.abs(d)))
    # Zero Crossing: işaret değişimi + gürültü eşiği
    zc = float(np.sum((x[:-1] * x[1:] < 0) & (np.abs(d) >= thr)))
    # Slope Sign Change: eğim işaret değişimi + eşik
    d1, d2 = d[:-1], d[1:]
    ssc = float(np.sum((d1 * d2 < 0) & ((np.abs(d1) >= thr) | (np.abs(d2) >= thr))))
    return [mav, wl, zc, ssc]


def feature_names(feature_set: str) -> List[str]:
    per_ch = {"universal": ["MAV", "RMS", "VAR", "MFD"], "hudgins": ["MAV", "WL", "ZC", "SSC"],
              "log": ["LOG_RMS", "LOG_MFD", "ZC", "SSC"]}[feature_set]
    names = [f"{ch}_{f}" for ch in CH_NAMES for f in per_ch]
    return names + ["IMU_AX_MEAN", "IMU_AY_MEAN", "IMU_AZ_MEAN"]


def extract_features(x_emg: np.ndarray, x_imu: np.ndarray, feature_set: str, zc_thr: float) -> np.ndarray:
    feats = []
    for i in range(len(x_emg)):
        if feature_set == "universal":
            feats.append(extract_window_features(x_emg[i], x_imu[i]))
        elif feature_set == "log":
            feats.append(extract_log_features(x_emg[i], x_imu[i]))
        else:
            row: List[float] = []
            for ch in range(4):
                row.extend(_hudgins_channel(x_emg[i][:, ch].astype(np.float64), zc_thr))
            row.extend([float(np.mean(x_imu[i][:, a])) for a in range(3)])
            feats.append(row)
    return np.asarray(feats, dtype=np.float32)


# ==============================================================================
# 2. MODELLER
# ==============================================================================

def build_models(names: List[str], args) -> Dict[str, Tuple[Pipeline, Dict[str, list]]]:
    """Her model: (StandardScaler + sınıflandırıcı Pipeline'ı, GridSearch parametre ızgarası)."""
    out: Dict[str, Tuple[Pipeline, Dict[str, list]]] = {}
    if "svm" in names:
        out["svm"] = (
            Pipeline([("scaler", StandardScaler()),
                      ("clf", SVC(kernel=args.svm_kernel, C=args.svm_c, gamma="scale",
                                  class_weight="balanced", decision_function_shape="ovo"))]),
            {"clf__C": [0.1, 1, 10, 100], "clf__gamma": ["scale", 0.01, 0.1]},
        )
    if "rf" in names:
        out["rf"] = (
            Pipeline([("scaler", StandardScaler()),
                      ("clf", RandomForestClassifier(n_estimators=args.rf_trees, max_depth=args.rf_depth,
                                                     class_weight="balanced", n_jobs=-1, random_state=42))]),
            {"clf__n_estimators": [10, 20, 50], "clf__max_depth": [6, 10, None]},
        )
    if "mlp" in names:
        # Shallow MLP: tek gizli katman (Ziya'nın Deep MLP'si 32-16 iki katmanlı Keras modelidir)
        out["mlp"] = (
            Pipeline([("scaler", StandardScaler()),
                      ("clf", MLPClassifier(hidden_layer_sizes=(args.mlp_hidden,), activation="relu",
                                            alpha=1e-3, max_iter=500, early_stopping=True,
                                            random_state=42))]),
            {"clf__hidden_layer_sizes": [(8,), (16,), (32,)], "clf__alpha": [1e-4, 1e-3, 1e-2]},
        )
    return out


def make_splits(y: np.ndarray, subjects: np.ndarray, args) -> List[Tuple[str, np.ndarray, np.ndarray]]:
    """(etiket, train_idx, test_idx) listesi döndürür."""
    uniq = sorted(set(subjects.tolist()))
    if args.split_strategy in ("loso", "loso_all") and len(uniq) < 2:
        sys.exit(f"[HATA] LOSO için en az 2 denek gerekir (bulunan: {uniq}).")

    if args.split_strategy == "loso":
        raw_t = str(args.test_subject)
        if raw_t in uniq:
            target = raw_t
        elif raw_t.zfill(2) in uniq:
            target = raw_t.zfill(2)
        elif f"s{raw_t.zfill(2)}" in uniq:
            target = f"s{raw_t.zfill(2)}"
        else:
            target = raw_t.zfill(2)
        if target not in uniq:
            sys.exit(f"[HATA] Test deneği '{target}' bulunamadı (mevcut: {uniq}). --test_subject ile seçin.")
        te = np.where(subjects == target)[0]
        tr = np.where(subjects != target)[0]
        return [(f"LOSO test={target}", tr, te)]

    if args.split_strategy == "loso_all":
        return [(f"LOSO test={s}", np.where(subjects != s)[0], np.where(subjects == s)[0]) for s in uniq]

    # train_tinyml.py ile BİREBİR aynı ayrım (seed 42 ile karıştır, ilk %80 eğitim):
    # SVM ile Deep MLP / 1D-CNN aynı test pencereleri üzerinde karşılaştırılır.
    idx = np.arange(len(y))
    np.random.seed(42)
    np.random.shuffle(idx)
    split = int(0.8 * len(y))
    tr, te = idx[:split], idx[split:]
    print("[NOT] Rastgele ayrımda örtüşen pencereler train/test'e dağılır; skor iyimser olur. "
          "Raporda LOSO sonuçlarını esas alın.")
    return [("Random 80/20", tr, te)]


# ==============================================================================
# 3. ANALİZ (PCA + ÖZNİTELİK ÖNEMİ)
# ==============================================================================

def run_analysis(X: np.ndarray, y: np.ndarray, names: List[str], out_dir: str):
    from sklearn.decomposition import PCA
    from sklearn.inspection import permutation_importance

    Xs = StandardScaler().fit_transform(X)
    pca = PCA().fit(Xs)
    cum = np.cumsum(pca.explained_variance_ratio_)
    n95 = int(np.searchsorted(cum, 0.95) + 1)
    print(f"\n[PCA] Varyansın %95'ini açıklamak için gereken bileşen sayısı: {n95} / {X.shape[1]}")
    print("      İlk 5 bileşen kümülatif varyans: " + ", ".join(f"{c:.2f}" for c in cum[:5]))

    X_tr, X_te, y_tr, y_te = train_test_split(Xs, y, test_size=0.25, stratify=y, random_state=0)
    rf = RandomForestClassifier(n_estimators=100, n_jobs=-1, random_state=0).fit(X_tr, y_tr)
    perm = permutation_importance(rf, X_te, y_te, n_repeats=5, random_state=0, n_jobs=-1)

    order = np.argsort(perm.importances_mean)[::-1]
    print("\n[ÖNEM] Öznitelik önemi (permutation, RF ile) - en önemli 10:")
    print(f"      {'Öznitelik':<14} {'Permutation':>12} {'RF Impurity':>12}")
    for i in order[:10]:
        print(f"      {names[i]:<14} {perm.importances_mean[i]:>12.4f} {rf.feature_importances_[i]:>12.4f}")

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "feature_importance.csv"), "w", encoding="utf-8") as f:
        f.write("feature,permutation_mean,permutation_std,rf_impurity\n")
        for i in order:
            f.write(f"{names[i]},{perm.importances_mean[i]:.6f},{perm.importances_std[i]:.6f},"
                    f"{rf.feature_importances_[i]:.6f}\n")
    with open(os.path.join(out_dir, "pca_variance.csv"), "w", encoding="utf-8") as f:
        f.write("component,explained_ratio,cumulative\n")
        for k, (r, c) in enumerate(zip(pca.explained_variance_ratio_, cum), start=1):
            f.write(f"{k},{r:.6f},{c:.6f}\n")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
        axes[0].plot(range(1, len(cum) + 1), cum, marker="o")
        axes[0].axhline(0.95, ls="--", c="gray")
        axes[0].set(title="PCA kümülatif açıklanan varyans", xlabel="Bileşen", ylabel="Oran")
        top = order[:12][::-1]
        axes[1].barh([names[i] for i in top], perm.importances_mean[top], xerr=perm.importances_std[top])
        axes[1].set(title="Permutation importance (RF)", xlabel="Accuracy düşüşü")
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, "feature_analysis.png"), dpi=150)
        plt.close(fig)
        print(f"[OK] Grafik kaydedildi: {os.path.join(out_dir, 'feature_analysis.png')}")
    except ImportError:
        pass


# ==============================================================================
# 4. C HEADER İHRACI
# ==============================================================================

def _c_array(name: str, values: np.ndarray, ctype: str = "float", per_line: int = 8) -> str:
    flat = np.asarray(values).ravel()
    if ctype == "float":
        # repr(float) her zaman '.' veya 'e' içerir (ör. 0.0, 1e-05) -> geçerli C float sabiti
        items = [f"{float(np.float32(v))!r}f" for v in flat]
    else:
        items = [str(int(v)) for v in flat]
    lines = ["    " + ", ".join(items[i:i + per_line]) for i in range(0, len(items), per_line)]
    return f"static const {ctype} {name}[{len(flat)}] = {{\n" + ",\n".join(lines) + "\n};\n"


def export_scaler_header(scaler: StandardScaler, path: str, names: List[str]):
    n = len(scaler.mean_)
    body = (
        "// train_classical.py tarafindan otomatik uretilmistir.\n"
        "// Z-score normalizasyon parametreleri (RF / MLP girdisi icin): x' = (x - mean) / scale\n"
        "// Oznitelik sirasi: " + ", ".join(names) + "\n\n"
        "#ifndef NUADA_SCALER_H_\n#define NUADA_SCALER_H_\n\n"
        f"#define NUADA_N_FEATURES {n}\n\n"
        + _c_array("nuada_scaler_mean", scaler.mean_)
        + _c_array("nuada_scaler_scale", scaler.scale_)
        + "\nstatic inline void nuada_scale_features(const float *in, float *out) {\n"
        "    for (int i = 0; i < NUADA_N_FEATURES; i++) {\n"
        "        out[i] = (in[i] - nuada_scaler_mean[i]) / nuada_scaler_scale[i];\n"
        "    }\n}\n\n#endif  // NUADA_SCALER_H_\n"
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    print(f"[OK] Scaler header: {path}")


def svm_reference_predict(pipe: Pipeline, X: np.ndarray) -> np.ndarray:
    """C koduyla birebir aynı mantık (float32): ihraç edilen SVM'in doğruluğunu sınamak için."""
    sc: StandardScaler = pipe.named_steps["scaler"]
    svm: SVC = pipe.named_steps["clf"]
    sv = svm.support_vectors_.astype(np.float32)
    coef = svm.dual_coef_.astype(np.float32)
    b = svm.intercept_.astype(np.float32)
    nsv = svm.n_support_
    start = np.concatenate([[0], np.cumsum(nsv)[:-1]])
    n_cls = len(svm.classes_)
    gamma = np.float32(svm._gamma)

    preds = []
    for x in X.astype(np.float32):
        xs = (x - sc.mean_.astype(np.float32)) / sc.scale_.astype(np.float32)
        if svm.kernel == "rbf":
            k = np.exp(-gamma * np.sum((sv - xs) ** 2, axis=1))
        else:
            k = sv @ xs
        votes = np.zeros(n_cls, dtype=int)
        p = 0
        for i in range(n_cls):
            for j in range(i + 1, n_cls):
                si, sj = slice(start[i], start[i] + nsv[i]), slice(start[j], start[j] + nsv[j])
                s = np.sum(coef[j - 1, si] * k[si]) + np.sum(coef[i, sj] * k[sj]) + b[p]
                votes[i if s > 0 else j] += 1
                p += 1
        preds.append(svm.classes_[int(np.argmax(votes))])
    return np.asarray(preds)


# ------------------------------------------------------------------------------
# SVM INT8 quantization (ESP32-S3 hedefi): SV/girdi INT8, dual katsayılar INT16
#   - Z-score'lu girdi ve support vector'ler tek ölçekle (s) int8'e çevrilir:
#       q = clip(rint(z / s), -127, 127),  s = percentile(|z_train|, clip_pct) / 127
#   - RBF uzaklığı tamamen tam sayı ile hesaplanır: d = Σ (q_sv - q_x)^2  (int32)
#       k = exp(-gamma * s^2 * d)
#   - Dual katsayılar satır başına ölçekle int16: coef ≈ coef_q * coef_scale[row]
# ------------------------------------------------------------------------------

def svm_quantize(pipe: Pipeline, X_train: np.ndarray, clip_pct: float = 99.5) -> Dict[str, Any]:
    sc: StandardScaler = pipe.named_steps["scaler"]
    svm: SVC = pipe.named_steps["clf"]
    z_tr = sc.transform(X_train)
    s = np.float32(np.percentile(np.abs(z_tr), clip_pct) / 127.0)
    sv_q = np.clip(np.rint(svm.support_vectors_ / s), -127, 127).astype(np.int8)
    # Dual katsayılar INT16: binlerce terimin birbirini götüren toplamı olduğu için INT8'de
    # yuvarlama hatası birikip doğruluğu ~15 puan düşürüyor (ölçüldü); INT16'da kayıp yok.
    c_scale = (np.abs(svm.dual_coef_).max(axis=1) / 32767.0).astype(np.float32)
    c_scale[c_scale == 0] = 1.0
    coef_q = np.clip(np.rint(svm.dual_coef_ / c_scale[:, None]), -32767, 32767).astype(np.int16)
    return {"s": s, "sv_q": sv_q, "coef_q": coef_q, "coef_scale": c_scale,
            "gamma_s2": np.float32(np.float32(svm._gamma) * s * s),
            "kernel": svm.kernel}


def _ovo_vote(K: np.ndarray, coef: np.ndarray, intercept: np.ndarray, nsv: np.ndarray,
              classes: np.ndarray, coef_scale: np.ndarray = None) -> np.ndarray:
    """libsvm one-vs-one oylaması (C koduyla aynı sıra, ölçekleme ve eşitlik kuralı)."""
    start = np.concatenate([[0], np.cumsum(nsv)[:-1]])
    n_cls = len(classes)
    cs = np.ones(n_cls - 1, dtype=np.float32) if coef_scale is None else coef_scale
    votes = np.zeros((K.shape[0], n_cls), dtype=np.int32)
    p = 0
    for i in range(n_cls):
        for j in range(i + 1, n_cls):
            si = slice(start[i], start[i] + nsv[i])
            sj = slice(start[j], start[j] + nsv[j])
            dec = (K[:, si] @ coef[j - 1, si]) * cs[j - 1] + (K[:, sj] @ coef[i, sj]) * cs[i] + intercept[p]
            win_i = dec > 0
            votes[win_i, i] += 1
            votes[~win_i, j] += 1
            p += 1
    return classes[np.argmax(votes, axis=1)]


def svm_int8_predict(pipe: Pipeline, q: Dict[str, Any], X: np.ndarray) -> np.ndarray:
    """INT8 SVM'in cihazdaki davranışını birebir taklit eder (C header ile aynı aritmetik)."""
    sc: StandardScaler = pipe.named_steps["scaler"]
    svm: SVC = pipe.named_steps["clf"]
    z = (X.astype(np.float32) - sc.mean_.astype(np.float32)) / sc.scale_.astype(np.float32)
    inv_s = np.float32(np.float32(1.0) / q["s"])
    xq = np.clip(np.rint(z * inv_s), -127, 127).astype(np.float64)
    svq = q["sv_q"].astype(np.float64)
    dot = xq @ svq.T  # tam sayı değerli, float64'te kesin
    if q["kernel"] == "rbf":
        d = (xq ** 2).sum(1)[:, None] + (svq ** 2).sum(1)[None, :] - 2 * dot
        K = np.exp(-q["gamma_s2"] * d.astype(np.float32)).astype(np.float32)
    else:
        K = (np.float32(q["s"] * q["s"]) * dot).astype(np.float32)
    return _ovo_vote(K, q["coef_q"].astype(np.float32), svm.intercept_.astype(np.float32),
                     svm.n_support_, svm.classes_, coef_scale=q["coef_scale"])


def export_svm_int8_header(pipe: Pipeline, q: Dict[str, Any], path: str, names: List[str]):
    sc: StandardScaler = pipe.named_steps["scaler"]
    svm: SVC = pipe.named_steps["clf"]
    n_sv, n_feat = q["sv_q"].shape
    n_cls = len(svm.classes_)
    nsv = svm.n_support_
    start = np.concatenate([[0], np.cumsum(nsv)[:-1]])
    flash = n_sv * n_feat + 2 * (n_cls - 1) * n_sv + 4 * (len(svm.intercept_) + 2 * n_feat + (n_cls - 1) + 3 * n_cls)
    ram = 4 * n_sv  # kernel tamponu

    if q["kernel"] == "rbf":
        kernel_code = (
            "        int32_t d = 0;\n"
            "        for (int f = 0; f < NUADA_SVM_N_FEATURES; f++) {\n"
            "            int32_t t = (int32_t)sv[f] - (int32_t)xq[f];\n"
            "            d += t * t;\n"
            "        }\n"
            "        k[s] = expf(-NUADA_SVM_GAMMA_S2 * (float)d);\n")
    else:
        kernel_code = (
            "        int32_t d = 0;\n"
            "        for (int f = 0; f < NUADA_SVM_N_FEATURES; f++) d += (int32_t)sv[f] * (int32_t)xq[f];\n"
            "        k[s] = NUADA_SVM_S2 * (float)d;\n")

    body = (
        "// train_classical.py tarafindan otomatik uretilmistir.\n"
        f"// SVM ({svm.kernel} kernel, one-vs-one), quantized (SV int8 / coef int16): {n_sv} support vector,\n"
        f"// ~{flash / 1024:.1f} KB flash, {ram / 1024:.1f} KB RAM (kernel tamponu).\n"
        "// Support vector'ler int8, dual katsayilar int16; RBF uzakligi tam sayi ile hesaplanir.\n"
        "// Z-score scaler gomuludur: ham oznitelik vektorunu dogrudan verin.\n"
        "// Oznitelik sirasi: " + ", ".join(names) + "\n"
        "// Siniflar: " + ", ".join(f"{c}={CLASS_NAMES[c]}" for c in svm.classes_) + "\n\n"
        "#ifndef NUADA_SVM_MODEL_H_\n#define NUADA_SVM_MODEL_H_\n\n#include <math.h>\n#include <stdint.h>\n\n"
        f"#define NUADA_SVM_N_FEATURES {n_feat}\n"
        f"#define NUADA_SVM_N_SV {n_sv}\n"
        f"#define NUADA_SVM_N_CLASSES {n_cls}\n"
        f"#define NUADA_SVM_INV_S {float(np.float32(1.0) / q['s'])!r}f\n"
        f"#define NUADA_SVM_GAMMA_S2 {float(q['gamma_s2'])!r}f\n"
        f"#define NUADA_SVM_S2 {float(np.float32(q['s'] * q['s']))!r}f\n\n"
        + _c_array("nuada_svm_mean", sc.mean_)
        + _c_array("nuada_svm_scale", sc.scale_)
        + _c_array("nuada_svm_classes", svm.classes_, ctype="int")
        + _c_array("nuada_svm_n_support", nsv, ctype="int")
        + _c_array("nuada_svm_sv_start", start, ctype="int")
        + _c_array("nuada_svm_sv_q", q["sv_q"], ctype="int8_t", per_line=19)
        + _c_array("nuada_svm_coef_q", q["coef_q"], ctype="int16_t", per_line=16)  # [(n_cls-1) x n_sv]
        + _c_array("nuada_svm_coef_scale", q["coef_scale"])
        + _c_array("nuada_svm_intercept", svm.intercept_)
        + "\n/* Ham oznitelik vektorunu alir, tahmin edilen sinif etiketini dondurur. */\n"
        "static inline int nuada_svm_predict(const float *x) {\n"
        "    int8_t xq[NUADA_SVM_N_FEATURES];\n"
        "    for (int f = 0; f < NUADA_SVM_N_FEATURES; f++) {\n"
        "        float z = (x[f] - nuada_svm_mean[f]) / nuada_svm_scale[f];\n"
        "        long v = lrintf(z * NUADA_SVM_INV_S);\n"
        "        xq[f] = (int8_t)(v > 127 ? 127 : (v < -127 ? -127 : v));\n"
        "    }\n"
        "    static float k[NUADA_SVM_N_SV];\n"
        "    for (int s = 0; s < NUADA_SVM_N_SV; s++) {\n"
        "        const int8_t *sv = &nuada_svm_sv_q[s * NUADA_SVM_N_FEATURES];\n"
        + kernel_code +
        "    }\n"
        "    int votes[NUADA_SVM_N_CLASSES] = {0};\n"
        "    int p = 0;\n"
        "    for (int i = 0; i < NUADA_SVM_N_CLASSES; i++) {\n"
        "        for (int j = i + 1; j < NUADA_SVM_N_CLASSES; j++) {\n"
        "            float si = 0.0f, sj = 0.0f;\n"
        "            for (int s = 0; s < nuada_svm_n_support[i]; s++) {\n"
        "                int idx = nuada_svm_sv_start[i] + s;\n"
        "                si += (float)nuada_svm_coef_q[(j - 1) * NUADA_SVM_N_SV + idx] * k[idx];\n"
        "            }\n"
        "            for (int s = 0; s < nuada_svm_n_support[j]; s++) {\n"
        "                int idx = nuada_svm_sv_start[j] + s;\n"
        "                sj += (float)nuada_svm_coef_q[i * NUADA_SVM_N_SV + idx] * k[idx];\n"
        "            }\n"
        "            float sum = si * nuada_svm_coef_scale[j - 1] + sj * nuada_svm_coef_scale[i]\n"
        "                        + nuada_svm_intercept[p];\n"
        "            votes[sum > 0.0f ? i : j]++;\n"
        "            p++;\n"
        "        }\n"
        "    }\n"
        "    int best = 0;\n"
        "    for (int c = 1; c < NUADA_SVM_N_CLASSES; c++) {\n"
        "        if (votes[c] > votes[best]) best = c;\n"
        "    }\n"
        "    return nuada_svm_classes[best];\n"
        "}\n\n#endif  // NUADA_SVM_MODEL_H_\n"
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    print(f"[OK] SVM INT8 header: {path} ({n_sv} support vector, ~{flash / 1024:.1f} KB flash, "
          f"{ram / 1024:.1f} KB RAM)")


def export_svm_header(pipe: Pipeline, path: str, names: List[str]):
    sc: StandardScaler = pipe.named_steps["scaler"]
    svm: SVC = pipe.named_steps["clf"]
    if svm.kernel not in ("rbf", "linear"):
        print(f"[UYARI] C ihracı sadece 'rbf' ve 'linear' kernel destekler (seçilen: {svm.kernel}). Atlandı.")
        return
    n_feat = svm.support_vectors_.shape[1]
    n_sv = svm.support_vectors_.shape[0]
    n_cls = len(svm.classes_)
    nsv = svm.n_support_
    start = np.concatenate([[0], np.cumsum(nsv)[:-1]])
    flash = 4 * (n_sv * n_feat + (n_cls - 1) * n_sv + len(svm.intercept_) + 2 * n_feat)

    kernel_code = (
        "        float d = 0.0f;\n"
        "        for (int f = 0; f < NUADA_SVM_N_FEATURES; f++) {\n"
        "            float t = sv[f] - xs[f];\n"
        "            d += t * t;\n"
        "        }\n"
        "        k[s] = expf(-NUADA_SVM_GAMMA * d);\n"
        if svm.kernel == "rbf" else
        "        float d = 0.0f;\n"
        "        for (int f = 0; f < NUADA_SVM_N_FEATURES; f++) d += sv[f] * xs[f];\n"
        "        k[s] = d;\n"
    )

    body = (
        "// train_classical.py tarafindan otomatik uretilmistir.\n"
        f"// SVM ({svm.kernel} kernel, one-vs-one), {n_sv} support vector, ~{flash / 1024:.1f} KB flash.\n"
        "// Z-score scaler modele gomuludur: ham 19'lu oznitelik vektorunu dogrudan verin.\n"
        "// Oznitelik sirasi: " + ", ".join(names) + "\n"
        "// Siniflar: " + ", ".join(f"{c}={CLASS_NAMES[c]}" for c in svm.classes_) + "\n\n"
        "#ifndef NUADA_SVM_MODEL_H_\n#define NUADA_SVM_MODEL_H_\n\n#include <math.h>\n\n"
        f"#define NUADA_SVM_N_FEATURES {n_feat}\n"
        f"#define NUADA_SVM_N_SV {n_sv}\n"
        f"#define NUADA_SVM_N_CLASSES {n_cls}\n"
        f"#define NUADA_SVM_GAMMA {float(svm._gamma):.9g}f\n\n"
        + _c_array("nuada_svm_mean", sc.mean_)
        + _c_array("nuada_svm_scale", sc.scale_)
        + _c_array("nuada_svm_classes", svm.classes_, ctype="int")
        + _c_array("nuada_svm_n_support", nsv, ctype="int")
        + _c_array("nuada_svm_sv_start", start, ctype="int")
        + _c_array("nuada_svm_support_vectors", svm.support_vectors_)
        + _c_array("nuada_svm_dual_coef", svm.dual_coef_)  # [(n_cls-1) x n_sv]
        + _c_array("nuada_svm_intercept", svm.intercept_)
        + "\n/* Ham oznitelik vektorunu alir, tahmin edilen sinif etiketini dondurur. */\n"
        "static inline int nuada_svm_predict(const float *x) {\n"
        "    float xs[NUADA_SVM_N_FEATURES];\n"
        "    for (int f = 0; f < NUADA_SVM_N_FEATURES; f++) {\n"
        "        xs[f] = (x[f] - nuada_svm_mean[f]) / nuada_svm_scale[f];\n"
        "    }\n"
        "    static float k[NUADA_SVM_N_SV];\n"
        "    for (int s = 0; s < NUADA_SVM_N_SV; s++) {\n"
        "        const float *sv = &nuada_svm_support_vectors[s * NUADA_SVM_N_FEATURES];\n"
        + kernel_code +
        "    }\n"
        "    int votes[NUADA_SVM_N_CLASSES] = {0};\n"
        "    int p = 0;\n"
        "    for (int i = 0; i < NUADA_SVM_N_CLASSES; i++) {\n"
        "        for (int j = i + 1; j < NUADA_SVM_N_CLASSES; j++) {\n"
        "            float sum = nuada_svm_intercept[p];\n"
        "            for (int s = 0; s < nuada_svm_n_support[i]; s++) {\n"
        "                int idx = nuada_svm_sv_start[i] + s;\n"
        "                sum += nuada_svm_dual_coef[(j - 1) * NUADA_SVM_N_SV + idx] * k[idx];\n"
        "            }\n"
        "            for (int s = 0; s < nuada_svm_n_support[j]; s++) {\n"
        "                int idx = nuada_svm_sv_start[j] + s;\n"
        "                sum += nuada_svm_dual_coef[i * NUADA_SVM_N_SV + idx] * k[idx];\n"
        "            }\n"
        "            votes[sum > 0.0f ? i : j]++;\n"
        "            p++;\n"
        "        }\n"
        "    }\n"
        "    int best = 0;\n"
        "    for (int c = 1; c < NUADA_SVM_N_CLASSES; c++) {\n"
        "        if (votes[c] > votes[best]) best = c;\n"
        "    }\n"
        "    return nuada_svm_classes[best];\n"
        "}\n\n#endif  // NUADA_SVM_MODEL_H_\n"
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    print(f"[OK] SVM header: {path} ({n_sv} support vector, ~{flash / 1024:.1f} KB flash)")
    if flash > 200 * 1024:
        print("[UYARI] SVM modeli büyük. Daha az support vector için C'yi düşürün, "
              "--svm_kernel linear deneyin veya eğitim verisini azaltın.")


def mlp_reference_predict(pipe: Pipeline, X: np.ndarray) -> np.ndarray:
    """C koduyla aynı float32 ileri yayılım (ReLU gizli katmanlar + argmax)."""
    sc: StandardScaler = pipe.named_steps["scaler"]
    mlp: MLPClassifier = pipe.named_steps["clf"]
    h = (X.astype(np.float32) - sc.mean_.astype(np.float32)) / sc.scale_.astype(np.float32)
    for li, (W, b) in enumerate(zip(mlp.coefs_, mlp.intercepts_)):
        h = h @ W.astype(np.float32) + b.astype(np.float32)
        if li < len(mlp.coefs_) - 1:
            h = np.maximum(h, 0)
    return mlp.classes_[np.argmax(h, axis=1)]


def export_mlp_header(pipe: Pipeline, path: str, names: List[str]):
    """sklearn MLPClassifier (ReLU) -> bağımsız C header (scaler gömülü, derleyici gerektirmez)."""
    sc: StandardScaler = pipe.named_steps["scaler"]
    mlp: MLPClassifier = pipe.named_steps["clf"]
    if mlp.activation != "relu":
        print(f"[UYARI] MLP C ihracı sadece ReLU destekler (seçilen: {mlp.activation}). Atlandı.")
        return
    sizes = [mlp.coefs_[0].shape[0]] + [W.shape[1] for W in mlp.coefs_]
    n_params = sum(W.size + b.size for W, b in zip(mlp.coefs_, mlp.intercepts_))
    max_w = max(sizes)

    arrays = _c_array("nuada_mlp_mean", sc.mean_) + _c_array("nuada_mlp_scale", sc.scale_) \
        + _c_array("nuada_mlp_classes", mlp.classes_, ctype="int")
    layer_calls = []
    for li, (W, b) in enumerate(zip(mlp.coefs_, mlp.intercepts_)):
        # W: [in x out], satır-öncelikli
        arrays += _c_array(f"nuada_mlp_w{li}", W) + _c_array(f"nuada_mlp_b{li}", b)
        relu = 1 if li < len(mlp.coefs_) - 1 else 0
        src, dst = ("a", "b") if li % 2 == 0 else ("b", "a")
        layer_calls.append(f"    nuada_mlp_dense({src}, {dst}, nuada_mlp_w{li}, nuada_mlp_b{li}, "
                           f"{W.shape[0]}, {W.shape[1]}, {relu});")
    out_buf = "b" if len(mlp.coefs_) % 2 == 1 else "a"

    body = (
        "// train_classical.py tarafindan otomatik uretilmistir.\n"
        f"// Shallow MLP, katmanlar: {' -> '.join(map(str, sizes))}, {n_params} parametre "
        f"(~{4 * n_params / 1024:.1f} KB flash).\n"
        "// Z-score scaler modele gomuludur: ham oznitelik vektorunu dogrudan verin.\n"
        "// Oznitelik sirasi: " + ", ".join(names) + "\n\n"
        "#ifndef NUADA_MLP_MODEL_H_\n#define NUADA_MLP_MODEL_H_\n\n"
        f"#define NUADA_MLP_N_FEATURES {sizes[0]}\n"
        f"#define NUADA_MLP_N_CLASSES {sizes[-1]}\n"
        f"#define NUADA_MLP_MAX_WIDTH {max_w}\n\n"
        + arrays +
        "\nstatic inline void nuada_mlp_dense(const float *in, float *out, const float *w, const float *b,\n"
        "                                   int n_in, int n_out, int relu) {\n"
        "    for (int o = 0; o < n_out; o++) {\n"
        "        float s = b[o];\n"
        "        for (int i = 0; i < n_in; i++) s += in[i] * w[i * n_out + o];\n"
        "        out[o] = (relu && s < 0.0f) ? 0.0f : s;\n"
        "    }\n"
        "}\n\n"
        "/* Ham oznitelik vektorunu alir, tahmin edilen sinif etiketini dondurur. */\n"
        "static inline int nuada_mlp_predict(const float *x) {\n"
        "    float a[NUADA_MLP_MAX_WIDTH], b[NUADA_MLP_MAX_WIDTH];\n"
        "    for (int f = 0; f < NUADA_MLP_N_FEATURES; f++) {\n"
        "        a[f] = (x[f] - nuada_mlp_mean[f]) / nuada_mlp_scale[f];\n"
        "    }\n"
        + "\n".join(layer_calls) + "\n"
        "    int best = 0;\n"
        "    for (int c = 1; c < NUADA_MLP_N_CLASSES; c++) {\n"
        f"        if ({out_buf}[c] > {out_buf}[best]) best = c;\n"
        "    }\n"
        "    return nuada_mlp_classes[best];\n"
        "}\n\n#endif  // NUADA_MLP_MODEL_H_\n"
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    print(f"[OK] MLP header: {path} ({' -> '.join(map(str, sizes))}, ~{4 * n_params / 1024:.1f} KB flash)")


def export_emlearn_header(pipe: Pipeline, path: str, c_name: str):
    try:
        import emlearn
    except ImportError:
        print("[UYARI] emlearn yüklü değil (pip install emlearn); RF/MLP C ihracı atlandı.")
        return
    # emlearn ağaçları varsayılan olarak int16 girdi/eşik kullanır; z-score'lu float öznitelikler
    # için bu eşikleri tam sayıya yuvarlar ve modeli bozar. Bu yüzden dtype='float' zorunlu.
    cmodel = emlearn.convert(pipe.named_steps["clf"], method="inline", dtype="float")
    cmodel.save(file=path, name=c_name)
    print(f"[OK] emlearn header: {path}  (girdi: nuada_scale_features() ile normalize edilmiş vektör)")


# ==============================================================================
# 5. ANA HAT
# ==============================================================================

def _run_fold(split_name, tr, te, X, y, subjects, models, args, detailed):
    """Tek bir train/test ayrımında tüm modelleri eğitir. Paralel çalışabilmesi için çıktıyı
    doğrudan basmak yerine satır listesi olarak döndürür."""
    from sklearn.base import clone
    log = [f"\n----- {split_name} | train={len(tr)} test={len(te)} -----"]
    X_tr, y_tr, X_te, y_te = X[tr], y[tr], X[te], y[te]
    if args.add_noise:
        # Gürültü ham öznitelik ölçeğinde: her sütunun std'sine oranla eklenir
        X_tr = X_tr + np.random.default_rng(42).normal(0, 1, X_tr.shape).astype(np.float32) \
            * (args.noise_level * (X_tr.std(axis=0) + 1e-9))

    res: Dict[str, Dict[str, Any]] = {}
    for mname, (pipe, grid) in models.items():
        model = clone(pipe)
        t0 = time.time()
        if args.tune:
            groups = subjects[tr]
            if len(set(groups)) >= 3:
                cv = GroupKFold(n_splits=min(5, len(set(groups))))
                search = GridSearchCV(model, grid, cv=cv, scoring="f1_macro", n_jobs=-1)
                search.fit(X_tr, y_tr, groups=groups)
            else:
                cv = StratifiedKFold(n_splits=args.cv_folds, shuffle=True, random_state=42)
                search = GridSearchCV(model, grid, cv=cv, scoring="f1_macro", n_jobs=-1)
                search.fit(X_tr, y_tr)
            model = search.best_estimator_
            log.append(f"  [{mname.upper()}] En iyi parametreler: {search.best_params_} "
                       f"(CV macro F1: {search.best_score_:.3f})")
        else:
            model.fit(X_tr, y_tr)
        fit_s = time.time() - t0

        y_pred = model.predict(X_te)
        acc = accuracy_score(y_te, y_pred)
        f1 = f1_score(y_te, y_pred, average="macro")
        res[mname] = {"acc": acc, "f1": f1, "model": model,
                      "y_true": y_te.tolist(), "y_pred": y_pred.tolist()}
        log.append(f"  [{mname.upper():<3}] Accuracy: %{acc * 100:5.2f} | Macro F1: {f1:.3f} | "
                   f"Eğitim: {fit_s:.1f} s")

        variants = [(mname, y_pred)]
        if mname == "svm" and args.quantize:
            # Cihazda çalışacak INT8 modelin doğruluğu (sadece eğitim verisinden kalibre edilir)
            q = svm_quantize(model, X_tr, args.quant_clip)
            y_q = svm_int8_predict(model, q, X_te)
            acc_q = accuracy_score(y_te, y_q)
            f1_q = f1_score(y_te, y_q, average="macro")
            res["svm_int8"] = {"acc": acc_q, "f1": f1_q, "model": model,
                               "y_true": y_te.tolist(), "y_pred": y_q.tolist()}
            log.append(f"  [SVM-INT8] Accuracy: %{acc_q * 100:5.2f} | Macro F1: {f1_q:.3f} | "
                       f"FP32 ile tahmin uyumu: %{np.mean(y_q == y_pred) * 100:.2f}")
            variants.append(("svm_int8", y_q))

        if detailed:
            for vname, yp in variants:
                labels = sorted(set(y_te.tolist()) | set(yp.tolist()))
                log.append(f"  [{vname.upper()}] rapor:")
                log.append(classification_report(y_te, yp, labels=labels,
                                                 target_names=[CLASS_NAMES[l] for l in labels],
                                                 zero_division=0))
                log.append("  Confusion Matrix (satır: gerçek, sütun: tahmin):")
                log.append(str(confusion_matrix(y_te, yp, labels=labels)))
    return log, res


def run(args):
    print("=" * 70)
    print("  NUADA KLASİK ML HATTI: SVM / Random Forest / Shallow MLP")
    print("=" * 70)

    if args.mock or not args.dataset_dir:
        x_emg, x_imu, y, subjects = generate_mock_dataset(num_samples_per_class=args.samples_per_class)
    else:
        x_emg, x_imu, y, subjects = load_csv_dataset(args.dataset_dir, max_files=args.max_files, notch=args.notch)
    subjects = np.asarray([str(s) for s in subjects])

    uniq, cnt = np.unique(y, return_counts=True)
    print(f"[VERI] {len(y)} pencere, {len(set(subjects))} denek | "
          + ", ".join(f"{CLASS_NAMES[u].split(' ')[0]}: {c}" for u, c in zip(uniq, cnt)))

    names = feature_names(args.feature_set)
    t0 = time.time()
    X = extract_features(x_emg, x_imu, args.feature_set, args.zc_threshold)
    if args.no_imu:
        X, names = X[:, :-3], names[:-3]
    print(f"[OZNITELIK] Set: {args.feature_set} | Boyut: {X.shape} | {time.time() - t0:.1f} s")

    const_cols = [names[i] for i in np.where(np.std(X, axis=0) < 1e-9)[0]]
    if const_cols:
        print(f"[UYARI] Sabit (bilgi taşımayan) öznitelikler: {', '.join(const_cols)}")

    if args.analyze:
        run_analysis(X, y, names, args.output_dir)

    models = build_models(args.models, args)
    splits = make_splits(y, subjects, args)
    from collections import defaultdict
    results: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: {"acc": [], "f1": []})
    pooled: Dict[str, Tuple[List[int], List[int]]] = defaultdict(lambda: ([], []))
    last_fitted: Dict[str, Pipeline] = {}

    # LOSO fold'ları birbirinden bağımsızdır; SVC tek çekirdek kullandığı için fold'ları
    # paralel çalıştırmak (joblib) toplam süreyi çekirdek sayısı oranında kısaltır.
    detailed = len(splits) == 1 or args.verbose
    n_jobs = 1 if len(splits) == 1 else args.n_jobs
    if n_jobs != 1:
        from joblib import Parallel, delayed
        print(f"\n[PARALEL] {len(splits)} fold, n_jobs={n_jobs} ile paralel çalıştırılıyor...")
        t0 = time.time()
        fold_out = Parallel(n_jobs=n_jobs, verbose=0)(
            delayed(_run_fold)(name, tr, te, X, y, subjects, models, args, detailed)
            for name, tr, te in splits)
        print(f"[PARALEL] Tamamlandı: {time.time() - t0:.1f} s")
    else:
        fold_out = [_run_fold(name, tr, te, X, y, subjects, models, args, detailed)
                    for name, tr, te in splits]

    for log_lines, fold_res in fold_out:
        print("\n".join(log_lines))
        for mname, r in fold_res.items():
            results[mname]["acc"].append(r["acc"])
            results[mname]["f1"].append(r["f1"])
            pooled[mname][0].extend(r["y_true"])
            pooled[mname][1].extend(r["y_pred"])
            if mname in models:
                last_fitted[mname] = r["model"]

    if len(splits) > 1:
        for mname, (yt, yp) in pooled.items():
            print(f"\n[{mname.upper()}] Tüm fold'ların birleşik raporu ({len(yt)} test penceresi):")
            print(classification_report(yt, yp, labels=list(range(5)), target_names=CLASS_NAMES,
                                        zero_division=0))
            print("  Birleşik Confusion Matrix (satır: gerçek, sütun: tahmin):")
            print(confusion_matrix(yt, yp, labels=list(range(5))))

    print("\n" + "=" * 70)
    print("  ÖZET" + (f" ({len(splits)} fold ortalaması ± std)" if len(splits) > 1 else ""))
    print("=" * 70)
    summary = {}
    for mname, r in results.items():
        a, f = np.array(r["acc"]), np.array(r["f1"])
        summary[mname] = {"accuracy_mean": float(a.mean()), "accuracy_std": float(a.std()),
                          "f1_macro_mean": float(f.mean()), "f1_macro_std": float(f.std()),
                          "per_split_accuracy": [float(v) for v in a]}
        print(f"  {mname.upper():<8} Accuracy: %{a.mean() * 100:5.2f} ± {a.std() * 100:4.2f} | "
              f"Macro F1: {f.mean():.3f} ± {f.std():.3f}")

    os.makedirs(args.output_dir, exist_ok=True)
    with open(os.path.join(args.output_dir, "results.json"), "w", encoding="utf-8") as fp:
        json.dump({"feature_set": args.feature_set, "split": args.split_strategy,
                   "n_windows": int(len(y)),
                   "settings": {
                       "dataset": "mock" if args.mock or not args.dataset_dir else args.dataset_dir,
                       "subjects": sorted(set(subjects.tolist())),
                       "split_strategy": args.split_strategy,
                       "notch": args.notch,
                       "feature_set": args.feature_set,
                       "no_imu": args.no_imu,
                       "svm_c": args.svm_c,
                       "tune": args.tune,  # True ise svm_c yerine GridSearch'ün seçtiği C kullanılır
                       "quantize": args.quantize,
                       "quant_clip": args.quant_clip if args.quantize else None,
                       "class_weight": {m: getattr(pipe.named_steps["clf"], "class_weight", None)
                                        for m, (pipe, _) in models.items()},
                   },
                   "results": summary}, fp, indent=2, ensure_ascii=False)
    print(f"\n[OK] Sonuçlar: {os.path.join(args.output_dir, 'results.json')}")

    if args.export_c:
        # Cihaza gidecek model tüm veriyle yeniden eğitilir (LOSO'daki son fold'un parametreleriyle)
        print("\n--- C Header İhracı (tüm veriyle yeniden eğitim) ---")
        for mname, fitted in last_fitted.items():
            from sklearn.base import clone
            final = clone(fitted).fit(X, y)
            if mname == "svm" and args.quantize:
                q = svm_quantize(final, X, args.quant_clip)
                agree = float(np.mean(svm_int8_predict(final, q, X) == final.predict(X)))
                print(f"[KONTROL] INT8 SVM ile FP32 sklearn tahmin uyumu (eğitim verisi): %{agree * 100:.2f}")
                export_svm_int8_header(final, q, os.path.join(args.output_dir, "nuada_svm_model.h"), names)
            elif mname == "svm":
                ref = svm_reference_predict(final, X)
                agree = float(np.mean(ref == final.predict(X)))
                print(f"[KONTROL] C mantığı (float32) ile sklearn tahmin uyumu: %{agree * 100:.2f}")
                export_svm_header(final, os.path.join(args.output_dir, "nuada_svm_model.h"), names)
            elif mname == "mlp":
                ref = mlp_reference_predict(final, X)
                agree = float(np.mean(ref == final.predict(X)))
                print(f"[KONTROL] MLP C mantığı (float32) ile sklearn tahmin uyumu: %{agree * 100:.2f}")
                export_mlp_header(final, os.path.join(args.output_dir, "nuada_mlp_model.h"), names)
            else:
                export_scaler_header(final.named_steps["scaler"],
                                     os.path.join(args.output_dir, "nuada_scaler.h"), names)
                export_emlearn_header(final, os.path.join(args.output_dir, f"nuada_{mname}_model.h"),
                                      f"nuada_{mname}")


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        description="Nuada klasik ML hattı (SVM / RF / shallow MLP)",
        formatter_class=lambda prog: argparse.HelpFormatter(prog, max_help_position=34),
    )
    p.add_argument("--dataset_dir", type=str, default="", metavar="DIR", help="Veri klasörü (UCI .txt veya Nuada .csv)")
    p.add_argument("--max_files", type=int, default=1000, metavar="N", help="Okunacak en fazla dosya sayısı")
    p.add_argument("--mock", action="store_true", help="Sentetik veri kullan")
    p.add_argument("--samples_per_class", type=int, default=150, metavar="N", help="Mock: sınıf başına pencere")
    p.add_argument("--feature_set", choices=["universal", "hudgins", "log"], default="universal", metavar="SET",
                   help="'universal' (MAV/RMS/VAR/MFD), 'hudgins' (MAV/WL/ZC/SSC) veya 'log' (--notch ile)")
    p.add_argument("--no_imu", action="store_true", help="3 IMU feature'ını çıkar, yalnızca EMG kullan")
    p.add_argument("--notch", action="store_true",
                   help="NUADA kayıtlarına 50 Hz filtresi uygula (firmware'de henüz yok)")
    p.add_argument("--zc_threshold", type=float, default=0.01, metavar="T", help="Hudgins ZC/SSC gürültü eşiği")
    p.add_argument("--models", nargs="+", choices=["svm", "rf", "mlp"], default=["svm", "rf", "mlp"],
                   help="Eğitilecek modeller")
    p.add_argument("--split_strategy", choices=["random", "loso", "loso_all"], default="random", metavar="STRAT",
                   help="'random' (%%80/%%20), 'loso' (tek denek) veya 'loso_all' (tüm denekler)")
    p.add_argument("--test_subject", type=str, default="01", metavar="ID", help="LOSO test deneği")
    p.add_argument("--tune", action="store_true", help="GridSearchCV ile hiperparametre araması")
    p.add_argument("--cv_folds", type=int, default=5, metavar="K", help="Tune için CV fold sayısı")
    p.add_argument("--svm_kernel", choices=["rbf", "linear"], default="rbf", help="SVM kernel")
    p.add_argument("--svm_c", type=float, default=10.0, metavar="C", help="SVM C parametresi")
    p.add_argument("--no_quantize", dest="quantize", action="store_false",
                   help="SVM INT8 quantization'ı kapat (varsayılan: açık; ESP32 hedefi)")
    # 99.5: 36 denek LOSO'da en iyi INT8 sonucu (99.9 -> %58.5, 99.5 -> %65.1, 98 -> %62.2; FP32 %67.6)
    p.add_argument("--quant_clip", type=float, default=99.5, metavar="P",
                   help="INT8 ölçeği için |z| yüzdelik kırpma değeri (varsayılan: 99.5)")
    p.add_argument("--rf_trees", type=int, default=20, metavar="N", help="RF ağaç sayısı (cihaz için küçük tutun)")
    p.add_argument("--rf_depth", type=int, default=10, metavar="D", help="RF en fazla derinlik")
    p.add_argument("--mlp_hidden", type=int, default=16, metavar="N", help="Shallow MLP gizli nöron sayısı")
    p.add_argument("--add_noise", action="store_true", help="Eğitim özniteliklerine Gauss gürültüsü ekle")
    p.add_argument("--noise_level", type=float, default=0.05, metavar="STD", help="Gürültü (sütun std'sinin oranı)")
    p.add_argument("--analyze", action="store_true", help="PCA ve öznitelik önem analizi")
    p.add_argument("--export_c", action="store_true", help="ESP32 için C header'ları üret")
    p.add_argument("--output_dir", type=str, default="classical_out", metavar="DIR", help="Çıktı klasörü")
    p.add_argument("--verbose", action="store_true", help="LOSO'da her fold için detaylı rapor")
    p.add_argument("--n_jobs", type=int, default=-1, metavar="N",
                   help="LOSO fold'larını paralel çalıştıracak işlem sayısı (-1: tüm çekirdekler)")
    return p.parse_args(argv)


if __name__ == "__main__":
    run(parse_args())
