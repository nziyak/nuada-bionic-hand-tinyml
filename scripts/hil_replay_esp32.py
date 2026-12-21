#!/usr/bin/env python3
"""
Nuada - ESP32-S3 Hardware-in-the-Loop (HIL) Real-Time Replay Benchmark
Streams unseen recorded 1000 Hz EMG + IMU windows from PC to the real ESP32-S3,
measures actual on-chip feature extraction + MLP + INT8 SVM latency (microseconds),
and reports real on-device accuracy & confusion matrix.
Zero external dependencies beyond pyserial.
"""
import argparse
import csv
import glob
import os
import struct
import sys
import time
import serial

GESTURES = ["rest", "fist", "open_hand", "pinch", "point"]
G2ID = {g: i for i, g in enumerate(GESTURES)}


def load_trial_windows(subject_dir: str, target_trial: int = 2, win_len: int = 200, hop: int = 50):
    windows = []
    files = sorted(glob.glob(os.path.join(subject_dir, "**/*.csv"), recursive=True))
    for fpath in files:
        with open(fpath, "r", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        if not rows or int(rows[0]["trial"]) != target_trial:
            continue
        g = rows[0]["gesture_label"]
        ang = int(rows[0]["angle_deg"])
        samples = [
            (
                int(r["emg1_raw"]), int(r["emg2_raw"]), int(r["emg3_raw"]), int(r["emg4_raw"]),
                int(r["ax_raw"]), int(r["ay_raw"]), int(r["az_raw"]),
            )
            for r in rows
        ]
        for s in range(0, len(samples) - win_len, hop):
            flat = [v for row in samples[s:s + win_len] for v in row]
            raw_bytes = struct.pack(f"<{win_len * 7}h", *flat)
            windows.append((raw_bytes, G2ID[g], g, ang))
    return windows


def percentile(vals, p):
    s = sorted(vals)
    idx = min(len(s) - 1, int(len(s) * p / 100.0))
    return s[idx]


def main():
    parser = argparse.ArgumentParser(description="ESP32-S3 HIL Real-Time Inference Replay")
    parser.add_argument("--port", default="/dev/ttyACM0", help="ESP32-S3 serial port")
    parser.add_argument("--subject_dir", default="data/s01", help="Subject directory containing gesture CSVs")
    parser.add_argument("--trial", type=int, default=2, help="Unseen trial number to replay (default: 2)")
    parser.add_argument("--realtime", action="store_true", help="Pace windows at true 20 Hz (50 ms hop)")
    parser.add_argument("--max_windows", type=int, default=0, help="Optional limit on number of windows (0=all)")
    args = parser.parse_args()

    windows = load_trial_windows(args.subject_dir, target_trial=args.trial)
    if args.max_windows > 0:
        windows = windows[:args.max_windows]
    print(f"[HIL] Loaded {len(windows)} unseen 200 ms windows from {args.subject_dir} (Trial {args.trial})")

    ser = serial.Serial(args.port, 115200, timeout=2.0)
    time.sleep(0.5)
    ser.reset_input_buffer()

    feat_us_list, mlp_us_list, svm_us_list = [], [], []
    y_true, mlp_preds, svm_preds = [], [], []

    t_start = time.time()
    for idx, (win_bytes, lbl, gname, ang) in enumerate(windows):
        t_hop = time.time()
        payload = b"\xAA\x55" + struct.pack("<I", idx) + win_bytes
        ser.write(payload)

        resp = ""
        while True:
            line = ser.readline().decode("utf-8", errors="replace").strip()
            if not line:
                break
            if line.startswith("RES,"):
                resp = line
                break

        if not resp:
            print(f"\n[WARN] Timeout at window {idx}")
            continue

        parts = resp.split(",")
        _, _, f_us, mp, m_us, sp, s_us = parts
        f_us, mp, m_us, sp, s_us = int(f_us), int(mp), int(m_us), int(sp), int(s_us)

        feat_us_list.append(f_us)
        mlp_us_list.append(m_us)
        svm_us_list.append(s_us)
        y_true.append(lbl)
        mlp_preds.append(mp)
        svm_preds.append(sp)

        if args.realtime or idx % 50 == 0 or idx == len(windows) - 1:
            ok_m = "OK" if mp == lbl else "XX"
            ok_s = "OK" if sp == lbl else "XX"
            sys.stdout.write(
                f"\r[{idx+1:4d}/{len(windows)}] deg={ang:2d}° True:{gname:<9} | "
                f"ESP32 MLP:{GESTURES[mp]:<9}({ok_m}) {(f_us+m_us)/1000:.2f}ms | "
                f"SVM:{GESTURES[sp]:<9}({ok_s}) {(f_us+s_us)/1000:.2f}ms"
            )
            sys.stdout.flush()

        if args.realtime:
            rem = 0.050 - (time.time() - t_hop)
            if rem > 0:
                time.sleep(rem)

    ser.close()
    elapsed = time.time() - t_start
    n = len(y_true)
    print(f"\n\n=== ESP32-S3 ON-DEVICE HIL RESULTS ({n} unseen windows in {elapsed:.1f} s) ===")

    mlp_acc = sum(1 for t, p in zip(y_true, mlp_preds) if t == p) * 100.0 / n
    svm_acc = sum(1 for t, p in zip(y_true, svm_preds) if t == p) * 100.0 / n

    tot_mlp = [f + m for f, m in zip(feat_us_list, mlp_us_list)]
    tot_svm = [f + s for f, s in zip(feat_us_list, svm_us_list)]

    mean = lambda xs: sum(xs) / len(xs)

    print(f"On-Device Accuracy (Unseen Trial {args.trial}, trained ONLY on Trial 1):")
    print(f"  MLP (19->64->32->5, FP32) : {mlp_acc:.2f}%")
    print(f"  SVM (RBF, INT8)           : {svm_acc:.2f}%")

    print("\nMeasured On-Chip ESP32-S3 Execution Latency (240 MHz Xtensa LX7):")
    print(f"  19-Feature Extraction : mean={mean(feat_us_list):.1f} us ({mean(feat_us_list)/1000:.3f} ms) | max={max(feat_us_list)} us")
    print(f"  MLP Inference         : mean={mean(mlp_us_list):.1f} us ({mean(mlp_us_list)/1000:.3f} ms) | max={max(mlp_us_list)} us")
    print(f"  INT8 SVM Inference    : mean={mean(svm_us_list):.1f} us ({mean(svm_us_list)/1000:.3f} ms) | max={max(svm_us_list)} us")
    print(f"  TOTAL (Feat + MLP)    : mean={mean(tot_mlp)/1000:.3f} ms | p99={percentile(tot_mlp, 99)/1000:.3f} ms | max={max(tot_mlp)/1000:.3f} ms")
    print(f"  TOTAL (Feat + SVM)    : mean={mean(tot_svm)/1000:.3f} ms | p99={percentile(tot_svm, 99)/1000:.3f} ms | max={max(tot_svm)/1000:.3f} ms")
    print(f"  50 ms Real-Time Budget Usage: MLP={mean(tot_mlp)/500:.2f}% | SVM={mean(tot_svm)/500:.2f}%")

    for title, preds in [("MLP Confusion Matrix", mlp_preds), ("INT8 SVM Confusion Matrix", svm_preds)]:
        cm = [[0] * 5 for _ in range(5)]
        for t, p in zip(y_true, preds):
            cm[t][p] += 1
        print(f"\n{title} (rows=true, cols=pred):")
        print("           " + " ".join(f"{g[:5]:>5}" for g in GESTURES))
        for i, g in enumerate(GESTURES):
            print(f"{g:<10} " + " ".join(f"{cm[i][j]:5d}" for j in range(5)))


if __name__ == "__main__":
    main()
