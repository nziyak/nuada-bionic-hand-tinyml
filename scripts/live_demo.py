#!/usr/bin/env python3
"""
NUADA canlı demo: ESP32 -> kişiye özel model -> virtual-bionic-hand simülasyonu.

1. Kısa kayıt alır (3 açı x 2 tur x 5 hareket), demo_data/<kişi> altına yazar.
2. Yalnızca bu kayıtlarla SVM eğitir (EMG; IMU sadece simülasyondaki kolu döndürür).
3. 50 ms'de bir tahmin yapar ve ws://localhost:8080 adresinden simülasyona gönderir.

Tahmin bilgisayarda çalışır; ESP32 kayıt firmware'i (esp32s3_ad8232_test) ile veri gönderir.
Elektrotlar kayıt ile demo arasında çıkarılmamalıdır.

Kullanım (tinyml/venv ile):
    python scripts/live_demo.py --subject demo1
    python scripts/live_demo.py --subject demo1            # tekrar açılırsa mevcut kayıtları kullanır
    python scripts/live_demo.py --replay data/s06/session_01 --angle 45   # donanımsız test

Simülasyon: cd Simulation/virtual-bionic-hand && npm install && npm run dev
Tarayıcıda Live modunu seçip Connect'e basın.
"""
import argparse
import csv
import json
import math
import sys
import threading
import time
from collections import Counter, deque
from pathlib import Path

import numpy as np
from scipy.signal import sosfilt, sosfilt_zi
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tinyml"), str(ROOT / "scripts")]
import record_live_emg as rec  # noqa: E402
from features import extract_log_features, mains_sos, remove_mains  # noqa: E402

WINDOW, HOP, VOTES = 200, 50, 5  # 200 ms pencere, 50 ms adım, son 5 tahminin çoğunluğu
EMG_COLS = ["emg1_raw", "emg2_raw", "emg3_raw", "emg4_raw"]
IMU_COLS = ["ax_raw", "ay_raw", "az_raw"]


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    data = np.array([[int(r[c]) for c in EMG_COLS + IMU_COLS] for r in rows], dtype=float)
    return data, rows[0]["gesture_label"], int(rows[0]["angle_deg"])


def emg_features(window):
    return extract_log_features(window, np.zeros((1, 3)))[:16]


def train(recordings):
    X, y = [], []
    for data, gesture, _ in recordings:
        emg = remove_mains(data[:, :4])
        for i in range(0, len(emg) - WINDOW + 1, HOP):
            X.append(emg_features(emg[i:i + WINDOW]))
            y.append(gesture)
    missing = set(rec.CORE_GESTURES) - set(y)
    if missing:
        sys.exit(f"[HATA] Eğitim kaydı eksik: {', '.join(sorted(missing))}")
    return make_pipeline(StandardScaler(), SVC(C=1.0)).fit(np.array(X), np.array(y))


class Predictor:
    """Örnekleri tek tek alır; her HOP örnekte bir sonuç döndürür."""

    def __init__(self, model):
        self.model = model
        self.sos = mains_sos()
        self.zi = None
        self.pending = []
        self.raw = np.empty((0, 7))
        self.clean = np.empty((0, 4))
        self.votes = deque(maxlen=VOTES)

    def push(self, sample):
        self.pending.append(sample)
        if len(self.pending) < HOP:
            return None
        chunk = np.array(self.pending, dtype=float)
        self.pending = []
        if self.zi is None:
            self.zi = sosfilt_zi(self.sos)[:, :, None] * chunk[:1, :4][None]
        clean, self.zi = sosfilt(self.sos, chunk[:, :4], axis=0, zi=self.zi)
        self.raw = np.vstack([self.raw, chunk])[-WINDOW:]
        self.clean = np.vstack([self.clean, clean])[-WINDOW:]
        if len(self.clean) < WINDOW:
            return None
        start = time.perf_counter()
        self.votes.append(str(self.model.predict([emg_features(self.clean)])[0]))
        latency = (time.perf_counter() - start) * 1000
        gesture, count = Counter(reversed(self.votes)).most_common(1)[0]
        # Eksen yönleri tools/replay.mjs ile aynı
        x, y, z = self.raw[:, 4:].mean(axis=0)
        return {
            "gesture": gesture,
            "confidence": count / len(self.votes),  # olasılık değil, son tahminlerin uyuşma oranı
            "emg": (np.sqrt((self.raw[:, :4] ** 2).mean(axis=0)) / 4095).round(4).tolist(),
            "pitch": round(math.degrees(math.atan2(-y, math.hypot(x, z))), 1),
            "roll": round(math.degrees(math.atan2(x, z)), 1),
            "yaw": 0,
            "inference_latency_ms": round(latency, 2),
            "timestamp": int(time.time() * 1000),
        }


class Broadcaster:
    """Son sonucu bağlı tarayıcılara gönderir. Yalnızca bu bilgisayardan erişilir."""

    def __init__(self, port):
        from websockets.sync.server import serve

        self.message, self.version = None, 0
        self.changed = threading.Condition()
        # localhost bazı sistemlerde ::1, bazılarında 127.0.0.1 olarak çözülür
        servers = []
        for host in ("127.0.0.1", "::1"):
            try:
                servers.append(serve(self.handle, host, port))
            except OSError as e:
                if host == "127.0.0.1":
                    sys.exit(f"[HATA] {port} portu açılamadı ({e}). Açık kalan demo veya mock:ws varsa kapatın.")
        for server in servers:
            threading.Thread(target=server.serve_forever, daemon=True).start()

    def handle(self, ws):
        from websockets.exceptions import ConnectionClosed

        print("\n[BİLGİ] Simülasyon bağlandı.")
        seen = 0
        try:
            while True:
                with self.changed:
                    self.changed.wait_for(lambda: self.version != seen)
                    seen, message = self.version, self.message
                ws.send(message)
        except ConnectionClosed:
            print("\n[BİLGİ] Simülasyon bağlantısı kapandı.")

    def send(self, result):
        with self.changed:
            self.message = json.dumps(result)
            self.version += 1
            self.changed.notify_all()


def serial_samples(ser):
    """ESP32 DATA satırlarını (örnek, None) olarak verir."""
    ser.reset_input_buffer()
    ser.readline()  # yarım kalmış satır
    last = time.time()
    while True:
        parts = ser.readline().decode("utf-8", errors="replace").strip().split(",")
        if len(parts) == 12 and parts[0] == "DATA":
            try:
                sample = [int(v) for v in parts[2:9]]
            except ValueError:
                continue
            last = time.time()
            yield sample, None
        elif time.time() - last > 5:
            sys.exit("\n[HATA] 5 saniyedir veri yok. USB kablosunu ve kayıt firmware'ini kontrol edin.")


def replay_samples(recordings, speed):
    """Kayıtları canlıymış gibi 1000 Hz akıtır; (örnek, gerçek hareket) verir."""
    start, n = time.perf_counter(), 0
    for data, gesture, _ in recordings:
        for sample in data:
            n += 1
            ahead = start + n / (rec.EXPECTED_HZ * speed) - time.perf_counter()
            if ahead > 0.005:
                time.sleep(ahead)
            yield sample, gesture


def run(model, samples, port):
    server = Broadcaster(port)
    predictor = Predictor(model)
    hits = Counter()
    totals = Counter()
    print(f"[HAZIR] Simülasyon adresi: ws://localhost:{port} | Çıkış: Ctrl+C")
    try:
        for sample, truth in samples:
            result = predictor.push(sample)
            if result is None:
                continue
            server.send(result)
            text = f"\r{result['gesture'].upper():<10} uyuşma {result['confidence']:4.0%} | kol {result['pitch']:+4.0f}°"
            if truth:
                totals[truth] += 1
                hits[truth] += result["gesture"] == truth
                text += f" | gerçek: {truth.upper():<10}"
            sys.stdout.write(text)
            sys.stdout.flush()
    except KeyboardInterrupt:
        pass
    print()
    if totals:
        for g in totals:
            print(f"  {g:<10} {hits[g] / totals[g]:.0%}")
        print(f"[SONUÇ] Doğruluk: {sum(hits.values()) / sum(totals.values()):.1%} ({sum(totals.values())} tahmin)")


def record(subject, port, mock):
    """Eksik kayıtları alır, (seri port, kayıt klasörü) döndürür."""
    base = ROOT / ("mock_data/demo" if mock else "demo_data")
    if mock:
        ser = rec.MockSerialDevice()
    else:
        if rec.serial is None:
            sys.exit("[HATA] pyserial yok: pip install -r tinyml/requirements.txt")
        port = port or rec.find_serial_port()
        if not port:
            sys.exit("[HATA] ESP32 bulunamadı. Portu --port ile verebilirsiniz (örn. COM9).")
        try:
            ser = rec.BufferedSerial(rec.serial.Serial(port, 115200, timeout=1.0))
        except rec.serial.SerialException as e:
            sys.exit(f"[HATA] {port} açılamadı: {e}")
        time.sleep(1.0)
    base.mkdir(parents=True, exist_ok=True)
    folder = base / subject / "session_01"
    expected = len(rec.TARGET_ANGLES) * 2 * len(rec.CORE_GESTURES)
    if len(list(folder.glob("*/*.csv"))) == expected:
        print(f"[BİLGİ] Mevcut kayıtlar kullanılıyor: {folder}\n"
              "        Elektrotlar o kayıttan sonra çıkarıldıysa yeni bir --subject adıyla yeniden kayıt alın.")
    else:
        rec.run_guided_protocol(ser, subject, base)
    return ser, folder


def load(folder):
    files = sorted(Path(folder).glob("*/*.csv"))
    if not files:
        sys.exit(f"[HATA] Kayıt bulunamadı: {folder}")
    return [read_csv(f) for f in files]


def main():
    p = argparse.ArgumentParser(description="NUADA canlı demo")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--subject", help="Demo yapan kişinin kodu (örn. demo1)")
    mode.add_argument("--replay", metavar="DIR", help="Donanımsız test: kayıtlı oturum klasörü")
    p.add_argument("--angle", type=int, default=45, choices=rec.TARGET_ANGLES,
                   help="--replay: eğitime girmeyen, oynatılacak kol açısı (varsayılan 45)")
    p.add_argument("--speed", type=float, default=1.0, help="--replay: oynatma hızı")
    p.add_argument("--port", help="ESP32 seri portu (varsayılan: otomatik)")
    p.add_argument("--ws-port", type=int, default=8080, help="Simülasyon portu (varsayılan 8080)")
    p.add_argument("--mock", action="store_true", help="--subject: ESP32 yerine sentetik sinyal")
    args = p.parse_args()

    if args.replay:
        recordings = load(args.replay)
        test = [r for r in recordings if r[2] == args.angle]
        if not test or args.speed <= 0:
            p.error("Seçilen açıda kayıt olmalı ve hız pozitif olmalı.")
        model = train([r for r in recordings if r[2] != args.angle])
        print(f"[REPLAY] {args.angle}° kayıtları eğitime girmedi, canlı akış gibi oynatılıyor.")
        run(model, replay_samples(test, args.speed), args.ws_port)
        return

    subject = args.subject.lower().strip()
    if not subject.replace("-", "").replace("_", "").isalnum():
        p.error("--subject yalnızca harf, rakam, - ve _ içerebilir.")
    ser, folder = record(subject, args.port, args.mock)
    try:
        model = train(load(folder))
        run(model, serial_samples(ser), args.ws_port)
    finally:
        ser.close()


if __name__ == "__main__":
    main()
