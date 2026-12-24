#!/usr/bin/env python3
"""
Nuada Bionic Hand - Synchronized 4x sEMG + 1x MPU6050 Live Recorder & Multi-Subject Session Manager
Supports 0°, 45°, and 90° limb position angles, randomized trials to prevent overfitting,
operator-controlled Enter-to-record trigger for zero-stress flawless data collection,
and logs raw labeled datasets for TinyML training. Includes --mock mode for testing without hardware.
"""

import math
import os
import statistics
import sys
import time
import random
import argparse
from pathlib import Path
import csv
import shutil
import tempfile
from datetime import datetime

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None

# Sabitler
EXPECTED_HZ = 1000     # Firmware EMG örnekleme hızı
ACCEL_SCALE = 8192.0  # LSB / g (±4g)
GYRO_SCALE = 65.5     # LSB / (deg/s) (±500 dps)
# Sinyal kontrolü (s01-s05 kayıtlarına göre seçilen başlangıç değerleri, kesin sınır değil)
MIN_ACTIVATION = 2.0  # En aktif kanal / aynı turun dinlenmesi
MAX_REST_MV = 25.0    # Dinlenmede 50 Hz çıkarıldıktan sonra kalan kas aktivitesi
MAX_HUM_MV = 15.0     # Dinlenmede 50 Hz ve harmonikleri
CORE_GESTURES = ["rest", "fist", "open_hand", "pinch", "point"]
TARGET_ANGLES = [0, 45, 90]
ANGLE_DESCRIPTIONS = {
    0: "0° (Ön Kol Yatay / Masada Düz)",
    45: "45° (Ön Kol Yarı Eğik / 45 Derece Açı)",
    90: "90° (Ön Kol Dikey / Dirsekten 90 Derece Dik)"
}

GESTURE_DESCRIPTIONS = {
    "rest": "El ve parmaklar tamamen serbest, kaslar gevşek.",
    "fist": "Parmakları tamamen kapatıp belirtilen eforla yumruğu sabit tutun.",
    "open_hand": "Parmakları tamamen açıp belirtilen eforla sabit tutun.",
    "pinch": "Başparmak ve işaret parmağı uçlarını birbirine bastırarak tutun (FPL + FDS).",
    "point": "İşaret parmağını ileri uzatın, diğer parmakları bükülü tutun (EI kası)."
}

class MockSerialDevice:
    """ESP32 donanımı bağlı değilken gerçekçi sentetik EMG ve IMU verisi üretir."""
    def __init__(self):
        self.start = time.perf_counter()
        self.count = 0
        self.current_gesture = "rest"
        self.current_angle = 0

    def set_context(self, gesture, angle):
        self.current_gesture = gesture.lower()
        self.current_angle = angle

    def reset_input_buffer(self):
        # Operatör beklerken geçen süreyi atla
        self.start = time.perf_counter() - self.count / EXPECTED_HZ

    def readline(self):
        self.count += 1  # 1000 Hz simülasyonu: örnek başına 1 ms
        now_ms = self.count
        ahead = self.start + self.count / EXPECTED_HZ - time.perf_counter()
        if ahead > 0:
            time.sleep(ahead)
        g = self.current_gesture
        ang = self.current_angle

        # Kanal başına RMS (ADC); sensör çıkışı gibi 0'da kırpılmış, dinlenme tabanı düşük
        sigma = {
            "rest": (8, 8, 10, 8),
            "fist": (150, 110, 60, 90),       # FDS, FPL yüksek
            "open_hand": (50, 50, 200, 50),   # ED yüksek
            "pinch": (40, 90, 60, 25),        # FPL yüksek
            "point": (60, 80, 110, 60),
        }.get(g, (8, 8, 10, 8))
        e1, e2, e3, e4 = (min(4095, max(0, int(random.gauss(0, x)))) for x in sigma)

        # Açıya göre IMU yerçekimi dağılımı (±4g aralığı, 1g = 8192 LSB)
        if ang == 0:
            ax = random.randint(-80, 80)
            ay = random.randint(-100, 100)
            az = 8192 + random.randint(-80, 80)
        elif ang == 45:
            ax = random.randint(-80, 80)
            ay = 5792 + random.randint(-80, 80)
            az = 5792 + random.randint(-80, 80)
        elif ang == 90:
            ax = random.randint(-80, 80)
            ay = 8192 + random.randint(-80, 80)
            az = random.randint(-120, 120)
        else:
            ax, ay, az = 0, 0, 8192

        gx = random.randint(-20, 20)
        gy = random.randint(-20, 20)
        gz = random.randint(-20, 20)

        line = f"DATA,{now_ms},{e1},{e2},{e3},{e4},{ax},{ay},{az},{gx},{gy},{gz}\n"
        return line.encode("utf-8")

    def close(self):
        pass

class BufferedSerial:
    """1000 satır/sn için toplu okuma (pyserial readline() bayt bayt okur, yetişmeyebilir)."""
    def __init__(self, ser):
        self.ser = ser
        self.buf = bytearray()

    def reset_input_buffer(self):
        self.ser.reset_input_buffer()
        self.buf.clear()

    def readline(self):
        while True:
            end = self.buf.find(b"\n")
            if end >= 0:
                line = bytes(self.buf[:end + 1])
                del self.buf[:end + 1]
                return line
            chunk = self.ser.read(max(1, self.ser.in_waiting))
            if not chunk:
                return b""  # zaman aşımı
            self.buf += chunk

    def close(self):
        self.ser.close()

def find_serial_port():
    """ESP32 portunu Linux, Windows ve macOS'ta USB üretici kimliğinden bulur."""
    if serial is None:
        return None
    # Espressif dahili USB, CP210x, CH34x, FTDI (öncelik sırasıyla)
    vids = [0x303A, 0x10C4, 0x1A86, 0x0403]
    ports = [p for p in list_ports.comports() if p.vid in vids]
    ports.sort(key=lambda p: (vids.index(p.vid), p.device))
    return ports[0].device if ports else None

def parse_args():
    parser = argparse.ArgumentParser(
        description="Nuada Bionic Hand - 4x EMG + MPU6050 Multi-Angle Synchronized Recorder",
        formatter_class=lambda prog: argparse.HelpFormatter(prog, max_help_position=36)
    )
    parser.add_argument("port", nargs="?", default=None,
                        help="Seri port (örn: COM9 veya /dev/ttyACM0). Belirtilmezse otomatik bulunur.")
    parser.add_argument("-b", "--baud", type=int, default=115200, metavar="BAUD",
                        help="Baud rate (varsayılan: 115200)")
    parser.add_argument("-s", "--subject", type=str, default=None, metavar="ID",
                        help="Denek kodu/adı (örn: s02, ahmet, test)")
    parser.add_argument("-g", "--gesture", type=str, default="unlabeled", metavar="NAME",
                        help="Hareket etiketi (örn: rest, fist, open_hand, pinch, point)")
    parser.add_argument("-a", "--angle", type=int, default=0, choices=[0, 45, 90], metavar="DEG",
                        help="Kol açısı (0, 45 veya 90 derece; varsayılan: 0)")
    parser.add_argument("-p", "--posture", type=str, default="neutral", metavar="POS",
                        help="Kol duruşu (örn: neutral, pronated; varsayılan: neutral)")
    parser.add_argument("-t", "--trial", type=int, default=1, metavar="N",
                        help="Tekrar/Deneme numarası (varsayılan: 1)")
    parser.add_argument("-d", "--duration", type=float, default=0.0, metavar="SEC",
                        help="Kayıt süresi (sn). 0 ise Ctrl+C'ye kadar kesintisiz kaydeder.")
    parser.add_argument("--trials-per-angle", type=int, default=2, metavar="N",
                        help="Rehberli modda açı başına tekrar sayısı (varsayılan: 2)")
    parser.add_argument("--trial-duration", type=float, default=5.0, metavar="SEC",
                        help="Rehberli modda hareket başına kayıt süresi (sn; varsayılan: 5.0)")
    parser.add_argument("--guided", action="store_true",
                        help="0°, 45° ve 90° açılarında operatör kontrollü rehberli oturumu başlatır.")
    parser.add_argument("--mock", action="store_true",
                        help="ESP32 donanımı olmadan simülasyon/demo modunda çalıştırır.")
    parser.add_argument("--check", action="store_true",
                        help="3 saniye veri akışını kontrol et, kalıcı kayıt oluşturma.")
    parser.add_argument("--session", type=int, default=1, metavar="N",
                        help="Oturum numarası (varsayılan 1, örn. --session 02)")
    parser.add_argument("--only", nargs=2, type=int, metavar=("ANGLE", "TRIAL"),
                        help="Guided: record only one angle and trial, e.g. --only 90 1")
    args = parser.parse_args()
    if args.only and (not args.guided or args.only[0] not in TARGET_ANGLES
                      or not 1 <= args.only[1] <= args.trials_per_angle):
        parser.error("--only requires --guided, angle 0/45/90 and a valid trial")
    if args.session < 1:
        parser.error("--session >= 1")
    if args.guided and (args.trials_per_angle < 1 or not 0 < args.trial_duration < float("inf")):
        parser.error("Tur sayısı ve kayıt süresi pozitif olmalı.")
    return args

def make_mini_bar(val, max_val=4095, width=6):
    """Generate a compact ASCII visual bar for terminal."""
    val = max(0, min(val, max_val))
    filled = int((val / max_val) * width)
    return "[" + "=" * filled + " " * (width - filled) + "]"

def record_trial(ser, csv_path, gesture, duration, subject="common", angle=0, posture="neutral", trial_idx=1, effort="unspecified", session=1):
    """
    Kayıt oturumunu çalıştırır ve doğrudan RAW verileri CSV'ye kaydeder.
    """
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    header = (
        "timestamp_iso,elapsed_sec,esp_time_ms,"
        "emg1_raw,emg2_raw,emg3_raw,emg4_raw,"
        "emg1_v,emg2_v,emg3_v,emg4_v,"
        "ax_raw,ay_raw,az_raw,gx_raw,gy_raw,gz_raw,"
        "ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps,"
        "gesture_label,angle_deg,posture,subject,trial,effort,session\n"
    )

    if hasattr(ser, "set_context"):
        ser.set_context(gesture, angle)

    ser.reset_input_buffer()
    # USB-CDC tamponunda kalabilecek 1-2 eski paketi atla
    for _ in range(3):
        ser.readline()
    with open(csv_path, "w", encoding="utf-8") as f_out:
        f_out.write(header)
        start_time = time.time()
        last_display_time = 0
        record_count = 0
        first_esp_ms = last_esp_ms = None
        last_data_time = start_time
        peak_e1 = peak_e2 = peak_e3 = peak_e4 = 0

        try:
            while True:
                if time.time() - last_data_time > 5:
                    sys.exit("5 saniyedir geçerli DATA paketi yok. Portu ve kayıt firmware'ini kontrol edin.")
                line = ser.readline().decode("utf-8", errors="replace").strip()
                if not line:
                    continue

                if not line.startswith("DATA,"):
                    if line.startswith("[") or line.startswith("="):
                        print(line)
                    continue

                parts = line.split(",")
                # Format: DATA,time_ms,e1,e2,e3,e4,ax,ay,az,gx,gy,gz
                if len(parts) == 12:
                    try:
                        esp_time_ms = int(parts[1])
                        e1 = int(parts[2])
                        e2 = int(parts[3])
                        e3 = int(parts[4])
                        e4 = int(parts[5])
                        ax = int(parts[6])
                        ay = int(parts[7])
                        az = int(parts[8])
                        gx = int(parts[9])
                        gy = int(parts[10])
                        gz = int(parts[11])

                        # Mühendislik birimleri (Referans/İzleme amaçlı)
                        e1_v = round((e1 * 3.3) / 4095.0, 3)
                        e2_v = round((e2 * 3.3) / 4095.0, 3)
                        e3_v = round((e3 * 3.3) / 4095.0, 3)
                        e4_v = round((e4 * 3.3) / 4095.0, 3)

                        ax_g = round(ax / ACCEL_SCALE, 3)
                        ay_g = round(ay / ACCEL_SCALE, 3)
                        az_g = round(az / ACCEL_SCALE, 3)

                        gx_dps = round(gx / GYRO_SCALE, 2)
                        gy_dps = round(gy / GYRO_SCALE, 2)
                        gz_dps = round(gz / GYRO_SCALE, 2)

                        now = time.time()
                        elapsed = now - start_time
                        iso_now = datetime.now().isoformat()

                        # CSV satırı yaz (RAW değerler aynen korunur)
                        f_out.write(
                            f"{iso_now},{elapsed:.3f},{esp_time_ms},"
                            f"{e1},{e2},{e3},{e4},"
                            f"{e1_v},{e2_v},{e3_v},{e4_v},"
                            f"{ax},{ay},{az},{gx},{gy},{gz},"
                            f"{ax_g},{ay_g},{az_g},{gx_dps},{gy_dps},{gz_dps},"
                            f"{gesture},{angle},{posture},{subject},{trial_idx},{effort},{session:02d}\n"
                        )
                        record_count += 1
                        last_data_time = now
                        if first_esp_ms is None:
                            first_esp_ms = esp_time_ms
                        last_esp_ms = esp_time_ms

                        # Son ekran yenilemesinden bu yana kanal tepe (peak) değerlerini tut
                        # (1000 Hz darbeli EMG sinyallerinin ekranda kaçırılmaması için; CSV ham kalır)
                        if e1 > peak_e1: peak_e1 = e1
                        if e2 > peak_e2: peak_e2 = e2
                        if e3 > peak_e3: peak_e3 = e3
                        if e4 > peak_e4: peak_e4 = e4

                        # Terminal görsel barı (~10 Hz, son 100 ms tepe değeri)
                        if (now - last_display_time) >= 0.10:
                            last_display_time = now
                            p1_v = (peak_e1 * 3.3) / 4095.0
                            p2_v = (peak_e2 * 3.3) / 4095.0
                            p3_v = (peak_e3 * 3.3) / 4095.0
                            p4_v = (peak_e4 * 3.3) / 4095.0
                            b1 = make_mini_bar(peak_e1, max_val=3100)
                            b2 = make_mini_bar(peak_e2, max_val=3100)
                            b3 = make_mini_bar(peak_e3, max_val=3100)
                            b4 = make_mini_bar(peak_e4, max_val=3100)
                            dur_str = f"{duration:4.1f}s" if duration > 0 else " CANLI "
                            disp = (
                                f"\r[{elapsed:4.1f}s/{dur_str}] "
                                f"CH1:{b1} {p1_v:.2f}V | "
                                f"CH2:{b2} {p2_v:.2f}V | "
                                f"CH3:{b3} {p3_v:.2f}V | "
                                f"CH4:{b4} {p4_v:.2f}V | "
                                f"IMU:({ax_g:+4.1f},{ay_g:+4.1f},{az_g:+4.1f})g"
                            )
                            sys.stdout.write(disp)
                            sys.stdout.flush()
                            peak_e1 = peak_e2 = peak_e3 = peak_e4 = 0

                        if duration > 0 and elapsed >= duration:
                            break

                    except ValueError:
                        continue

        except KeyboardInterrupt:
            if duration > 0:
                raise
            print("\n[BİLGİ] Kayıt durduruldu (Ctrl+C).")

    print(f"\n[OK] {record_count} satır kaydedildi -> {csv_path}")
    if record_count > 1 and last_esp_ms > first_esp_ms:
        hz = (record_count - 1) * 1000 / (last_esp_ms - first_esp_ms)
        print(f"     Ölçülen örnekleme hızı: {hz:.0f} Hz")
        if hz < EXPECTED_HZ * 0.95:
            print(f"[UYARI] Beklenen {EXPECTED_HZ} Hz. Firmware güncel mi, satır kaybı var mı kontrol edin!")
    return record_count

def signal_levels(csv_path):
    """Kanal başına (kas aktivitesi, 50 Hz gürültü) RMS değerlerini mV olarak döndürür.

    50 Hz ve harmonikleri 20 ms'de bir tekrar eder: 1 saniyelik bloklarda 20 fazın
    ortalaması gürültüyü, kalan kısım kas aktivitesini verir. Ham CSV değişmez.
    """
    with open(csv_path, encoding="utf-8") as f:
        rows = [[int(r[f"emg{c}_raw"]) for c in range(1, 5)] for r in csv.DictReader(f)]
    mv = 3300 / 4095
    result = []
    for channel in zip(*rows):
        clean, hum = [], []
        for start in range(0, len(channel) - 999, 1000):
            block = channel[start:start + 1000]
            phase = [sum(block[p::20]) / 50 for p in range(20)]
            mean = sum(phase) / 20
            clean.append(math.sqrt(sum((v - phase[i % 20]) ** 2 for i, v in enumerate(block)) / 1000))
            hum.append(math.sqrt(sum((p - mean) ** 2 for p in phase) / 20))
        if not clean:
            return None  # 1 saniyeden kısa kayıt
        result.append((statistics.median(clean) * mv, statistics.median(hum) * mv))
    return result or None

def check_signal(csv_path, gesture, rest_path):
    """Kaydı yazdırır; tekrar önerilecek bir sorun varsa açıklamasını, yoksa None döndürür."""
    levels = signal_levels(csv_path)
    if levels is None:
        return None
    if gesture == "rest":
        print("Dinlenme: " + " | ".join(f"CH{i} {c:.0f} mV (50 Hz: {h:.0f})" for i, (c, h) in enumerate(levels, 1)))
        problems = []
        tense = [f"CH{i}" for i, (c, _) in enumerate(levels, 1) if c > MAX_REST_MV]
        noisy = [f"CH{i}" for i, (_, h) in enumerate(levels, 1) if h > MAX_HUM_MV]
        if tense:
            problems.append(f"{', '.join(tense)} dinlenmede aktif. Kolu destekleyip tamamen gevşetin.")
        if noisy:
            problems.append(f"{', '.join(noisy)} 50 Hz gürültülü. Pedleri, kabloları ve laptopun şarjda olmadığını kontrol edin.")
        return " ".join(problems) or None
    rest = signal_levels(rest_path) if rest_path else None
    if rest is None:
        return None
    # Çok sessiz kanallarda oran şişmesin diye payda en az 1 mV
    ratios = [c / max(r, 1.0) for (c, _), (r, _) in zip(levels, rest)]
    print("Dinlenmeye oran: " + " | ".join(f"CH{i} {r:.1f}x" for i, r in enumerate(ratios, 1)))
    if max(ratios) < MIN_ACTIVATION:
        return f"Sinyal zayıf: en aktif kanal dinlenmenin {max(ratios):.1f} katı (hedef en az {MIN_ACTIVATION:g})."
    return None

def run_guided_protocol(ser, subject, root_data_dir, trials_per_angle=2, trial_duration=5.0, session=1, only=None):
    """
    0°, 45° ve 90° açı durumlarını içeren, operatör kontrollü (Enter ile tetiklenen) rehberli oturum.
    """
    session_dir = Path(root_data_dir) / subject / f"session_{session:02d}"
    print(f"Oturum: {session_dir}")
    dur_label = f"{trial_duration:g}"
    print("\n" + "="*75)
    print(f"  NUADA ÇOKLU DENEK & ÇOKLU AÇI REHBERLİ KAYIT SİSTEMİ: [{subject.upper()}]")
    print("="*75)
    print("Operatör Kontrollü Protokol:")
    angles = [only[0]] if only else TARGET_ANGLES
    trials = [only[1]] if only else range(1, trials_per_angle + 1)
    print(" • Açılar:", angles)
    print(f" • Hareketler   : {', '.join([g.upper() for g in CORE_GESTURES])}")
    labels = {"moderate": "RAHAT EFOR", "strong": "GÜÇLÜ EFOR",
              "natural": "DOĞAL EFOR", "none": "DİNLENME (eli tamamen gevşet)"}
    order = ["moderate", "strong"]
    random.Random(subject.lower().strip()).shuffle(order)
    if trials_per_angle == 1:
        order = ["natural"]
    plan = [order[i % len(order)] for i in range(trials_per_angle)]
    print(" • Her açıda efor sırası (rest hariç):", " -> ".join(labels[plan[t-1]] for t in trials))
    print(f" • Kayıt Akışı  : Pozisyon + hareket sabitlenince [ENTER] -> {dur_label} sn kayıt -> gevşe/dinlen.")
    print(" • Sıralama     : Aktif hareketler her turda rastgele karıştırılır.")
    print("="*75)

    total_recordings = len(angles) * len(trials) * len(CORE_GESTURES)
    print(f"Toplam Alınacak Kayıt: {len(angles)} açı x {len(trials)} tekrar x {len(CORE_GESTURES)} hareket = {total_recordings} dosya.")
    input("\nHazırsanız BAŞLAMAK için [ENTER] tuşuna basınız...")

    done = set()
    for file in session_dir.glob("*/*.csv"):
        with file.open(encoding="utf8") as stream:
            reader = csv.DictReader(stream)
            row = next(reader)
            if int(row.get("session", 1)) != session:
                sys.exit(f"Oturum hatası: {file}")
            key = (int(row["angle_deg"]), int(row["trial"]), row["gesture_label"])
            expected = "none" if key[2]=="rest" else plan[key[1]-1]
            if row["subject"] != subject or row["effort"] != expected or key in done or 1+sum(1 for _ in reader) < EXPECTED_HZ*trial_duration*0.95:
                sys.exit(f"Kontrol gerekli: {file}")
            done.add(key)
    current_step = sum(a in angles and t in trials for a, t, _ in done)
    print(f"{current_step} tamamlanan kayit atlanacak.")
    for angle in angles:
        if all((angle,t,g) in done for t in trials for g in CORE_GESTURES):
            continue
        angle_desc = ANGLE_DESCRIPTIONS[angle]
        print("\n" + "#"*75)
        print(f"  >>> KOL AÇISINI AYARLAYIN: [ {angle_desc.upper()} ] <<<")
        print("#"*75)
        print(f"Lütfen deneğin kolunu {angle_desc} konumuna getirmesini sağlayın.")
        input(f"Kol {angle}° açısına yerleştiğinde DEVAM ETMEK için [ENTER] tuşuna basınız...")

        for trial in trials:
            if all((angle,trial,g) in done for g in CORE_GESTURES):
                continue
            active_gestures = [g for g in CORE_GESTURES if g != "rest"]
            random.shuffle(active_gestures)
            round_gestures = ["rest"] + active_gestures

            effort_tag = labels[plan[trial - 1]]
            print(f"\n--- Açı: {angle}° | Tur: {trial}/{trials_per_angle} | {effort_tag} ---")

            for gesture in round_gestures:
                if (angle,trial,gesture) in done: continue
                current_step += 1
                g_desc = GESTURE_DESCRIPTIONS.get(gesture, "")
                effort = "none" if gesture == "rest" else plan[trial - 1]
                print("\n" + "-"*70)
                print(f"[{current_step}/{total_recordings}] Açı: {angle}° | Tur {trial}/{trials_per_angle} | >>> {gesture.upper()} <<<")
                print(f"Efor   : {labels[effort]}")
                print(f"Talimat: {g_desc}")
                print("-"*70)

                while True:
                    input("» Denek hareketi yaptı/hazırsa KAYIT İÇİN [ENTER]'a basınız... ")
                    print(f">>> {dur_label} SANİYELİK KAYIT ALINIYOR (Sabit tutun)...")

                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    folder = session_dir / gesture
                    filename = f"{gesture}_deg{angle}_trial{trial}_{ts}.csv"
                    csv_path = os.path.join(folder, filename)

                    if shutil.disk_usage(root_data_dir).free < 50 * 1024**2:
                        print("[UYARI] Diskte 50 MB'dan az yer var.")
                    partial = csv_path + ".partial"
                    count = record_trial(ser, partial, gesture=gesture, duration=trial_duration,
                                         subject=subject, angle=angle, posture="neutral", trial_idx=trial, effort=effort, session=session)
                    if count < EXPECTED_HZ * trial_duration * 0.95:
                        sys.exit("Örnek sayısı düşük. Son kayıt .partial olarak ayrıldı.")
                    os.rename(partial, csv_path)
                    print(f"[TAMAMLANDI] {filename}")

                    rests = sorted((session_dir / "rest").glob(f"rest_deg{angle}_trial{trial}_*.csv"))
                    problem = check_signal(csv_path, gesture, rests[-1] if rests else None)
                    if not problem:
                        break
                    print(f"[UYARI] {problem}")
                    if input("Tekrar almak için [ENTER], bu kaydı kabul etmek için [k] + [ENTER]: ").strip().lower() == "k":
                        break
                    os.rename(csv_path, csv_path + ".rejected")

                if current_step < total_recordings:
                    print("[TAMAM] Kayıt bitti. Deneğin elini gevşetmesini ve serbest bırakmasını söyleyin.")

    print("\n" + "="*75)
    print(f"Denek [{subject}] için seçilen kayıtlar tamamlandı.")
    print(f"Kayıtlar: {session_dir}")
    print("="*75)

def main():
    args = parse_args()
    port = args.port if args.port else find_serial_port()
    baudrate = args.baud
    is_mock = args.mock

    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(script_dir, ".."))
    data_dir = os.path.join(project_root, "mock_data" if is_mock else "data")
    os.makedirs(data_dir, exist_ok=True)

    if is_mock:
        print("\n[BİLGİ] Mock modu: Sentetik EMG ve IMU sinyalleri üretiliyor.")
        ser = MockSerialDevice()
    else:
        if serial is None:
            print("[HATA] pyserial kütüphanesi bulunamadı. 'pip install pyserial' çalıştırınız.")
            sys.exit(1)

        if not port:
            print("[HATA] ESP32 seri portu bulunamadı. Portu elle verebilirsiniz (örn: COM9 veya /dev/ttyACM0).")
            print("İpucu: Donanım bağlı değilken arayüzü ve akışı görmek için '--mock' parametresini kullanabilirsiniz:")
            print("       python3 scripts/record_live_emg.py --mock --guided\n")
            sys.exit(1)

        try:
            ser = BufferedSerial(serial.Serial(port, baudrate, timeout=1.0))
            time.sleep(1.0) # ESP32 açılış beklemesi
        except Exception as e:
            print(f"[HATA] Seri porta bağlanılamadı ({port}): {e}")
            print(f"İpucu: Portu kullanan başka program (seri monitör) varsa kapatın. Linux'ta: sudo chmod 666 {port}")
            sys.exit(1)

    try:
        if args.check:
            print(f"Kaynak: {'MOCK' if is_mock else port} | Boş alan: {shutil.disk_usage(data_dir).free / 1024**2:.0f} MiB")
            with tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "check.csv")
                count = record_trial(ser, path, "rest", 3)
                with open(path, encoding="utf-8") as stream:
                    rows = list(csv.DictReader(stream))
                stamps = [int(row["esp_time_ms"]) for row in rows]
                if count < 3 * EXPECTED_HZ * 0.95 or any(b <= a for a, b in zip(stamps, stamps[1:])):
                    sys.exit("Örnek sayısı düşük veya zaman damgaları sıralı değil.")
                for key in ("emg1_raw", "emg2_raw", "emg3_raw", "emg4_raw", "ax_raw", "ay_raw", "az_raw"):
                    values = [int(row[key]) for row in rows]
                    print(f"{key}: {min(values)}..{max(values)}")
                    if min(values) == max(values):
                        print(f"[UYARI] {key} sabit kaldı.")
                print("Paket akışı kontrol edildi. Bu test elektrot temasını doğrulamaz.")
            return
        if args.guided:
            subject = args.subject or input("Denek kodu (örn. s02): ")
        else:
            subject = args.subject or "common"
        subject = subject.lower().strip()
        if subject in ("s01", "01", "1", "s1") or not subject.replace("-", "").replace("_", "").isalnum():
            sys.exit("Geçerli bir denek kodu girin (örn. s02). S01 pilot kayıtlara ayrıldı.")
        if args.guided:
            run_guided_protocol(ser, subject, data_dir,
                                trials_per_angle=args.trials_per_angle,
                                trial_duration=args.trial_duration, session=args.session, only=args.only)
        else:
            gesture = args.gesture.lower().strip()
            duration = args.duration
            angle = args.angle
            posture = args.posture.lower().strip()
            trial = args.trial

            if subject != "common":
                target_dir = Path(data_dir) / subject / f"session_{args.session:02d}" / gesture
            else:
                target_dir = data_dir

            timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
            csv_filename = f"{gesture}_deg{angle}_trial{trial}_{timestamp_str}.csv"
            csv_path = os.path.join(target_dir, csv_filename)

            print("\n==========================================================================")
            print("  NUADA - 4x sEMG + MPU6050 EŞ ZAMANLI CANLI VERİ TOPLAMA VE KAYIT SİSTEMİ")
            print("==========================================================================")
            print(f"Mod             : {'MOCK' if is_mock else f'SERİ PORT ({port} @ {baudrate})'}")
            print(f"Denek (Subject) : {subject}")
            print(f"Kol Açısı       : {angle}° ({ANGLE_DESCRIPTIONS.get(angle, '')})")
            print(f"Hedef Hareket   : >> {gesture.upper()} << (Deneme: {trial})")
            if duration > 0:
                print(f"Kayıt Süresi    : {duration:.1f} saniye (Otomatik sonlanacak)")
            else:
                print(f"Kayıt Süresi    : Kesintisiz (Durdurmak için: Ctrl + C)")
            print(f"Kayıt Dosyası   : {csv_path}")
            print("--------------------------------------------------------------------------")

            record_trial(ser, csv_path, gesture=gesture, duration=duration, 
                         subject=subject, angle=angle, posture=posture, trial_idx=trial, session=args.session)
    finally:
        ser.close()

if __name__ == "__main__":
    main()
