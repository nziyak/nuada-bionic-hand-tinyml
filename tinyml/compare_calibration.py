#!/usr/bin/env python3
"""
Nuada - Yeni kullanıcı için ne kadar kalibrasyon verisi gerekir?

Aynı test verisinde, denek bazında kıyaslanan durumlar:
  genel        : test deneği eğitimde hiç yok (LOSO), kalibrasyon yok
  genel+kalib  : diğer denekler + bu denekten sınıf başına N saniye
                 (kalibrasyon toplam ağırlığı = genel verinin toplam ağırlığı)
  genel+kalib (ağırlıksız) : aynısı, her pencere eşit ağırlıkta
  kişisel      : yalnızca bu deneğin N saniyesi

DENEY A (oturum içi): session_01'de her hareketin 3 açı x 2 tur = 6 ayrı kaydı vardır.
  Kalibrasyona her açıdan bir tur, teste aynı açıların diğer turu girer. Üç açının üçünün de
  aynı turdan geldiği iki desen atılır (tur = efor olduğu için), kalan 6 desenin ortalaması alınır.
  Böylece iki tarafta da iki efor ve üç açı bulunur, hiçbir kayıt iki tarafta birden yer almaz.
DENEY B (oturumlar arası): session_01'den kalibre edilir, session_02'de test edilir.

N saniye üç açıya eşit bölünür: her kayıttan ilk N/3 saniye. Süre değişince koşullar değişmez.
Pencere 200 ms, adım 50 ms. Scaler yalnızca eğitim verisinden hesaplanır (Pipeline içinde).
Pilot klasörler (PILOT.md içeren s01 dahil) kullanılmaz.

Kullanım:
    tinyml/venv/bin/python tinyml/compare_calibration.py              # SVM (live_demo.py ile aynı)
    tinyml/venv/bin/python tinyml/compare_calibration.py --model rf
"""
import argparse
import itertools
import os
from collections import defaultdict
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from features import extract_log_features, remove_mains

ROOT = Path(__file__).resolve().parent.parent
GESTURES = ["rest", "fist", "open_hand", "pinch", "point"]
ANGLES = [0, 45, 90]
WIN, HOP = 200, 50
PATTERNS = [p for p in itertools.product((1, 2), repeat=3) if len(set(p)) == 2]
METHODS = ["genel", "genel+kalib", "genel+kalib (ağırlıksız)", "kişisel"]


def load(data_dir, imu):
    """{(denek, oturum): {(hareket, açı, tur): (X, pencere_bitiş_örneği, efor)}}"""
    recs = defaultdict(dict)
    for f in sorted(Path(data_dir).glob("s[0-9]*/**/*.csv")):
        if (Path(data_dir) / f.relative_to(data_dir).parts[0] / "PILOT.md").is_file():
            continue
        df = pd.read_csv(f)
        r = df.iloc[0]
        if len(df) < 5000 or df.gesture_label.nunique() != 1:
            raise SystemExit(f"[HATA] Eksik veya karışık kayıt: {f}")
        emg = remove_mains(df[[f"emg{c}_raw" for c in range(1, 5)]].values)  # causal
        acc = df[["ax_g", "ay_g", "az_g"]].values
        starts = np.arange(0, len(df) - WIN + 1, HOP)
        X = np.array([extract_log_features(emg[i:i + WIN], acc[i:i + WIN]) for i in starts])
        session = int(r.get("session", 1)) if not pd.isna(r.get("session", 1)) else 1
        key = (r.gesture_label, int(r.angle_deg), int(r.trial))
        group = recs[r.subject, session]
        if key in group:
            raise SystemExit(f"[HATA] Aynı koşul iki kez kaydedilmiş: {f}")
        group[key] = (X if imu else X[:, :16], starts + WIN, r.effort)
    return dict(recs)


def stack(group, keys, seconds=None, every=1):
    X, y = [], []
    for k in keys:
        x, end, _ = group[k]
        x = x if seconds is None else x[end <= seconds * 1000 + 1e-6]
        X.append(x[::every])
        y += [GESTURES.index(k[0])] * len(X[-1])
    return np.vstack(X), np.array(y)


def new_model(kind):
    if kind == "rf":
        return make_pipeline(StandardScaler(), RandomForestClassifier(200, min_samples_leaf=3, random_state=0, n_jobs=1))
    return make_pipeline(StandardScaler(), SVC(C=1.0))


def fit(kind, X, y, w=None):
    m = new_model(kind)
    return m.fit(X, y, **({} if w is None else {f"{m.steps[-1][0]}__sample_weight": w}))


def job(kind, recs, subject, pattern, durations, target):
    """target None: deney A. Aksi halde deney B'nin test oturumu."""
    own = recs[subject, 1]
    cal = [(g, a, t) for g in GESTURES for a, t in zip(ANGLES, pattern)]
    if target is None:
        test_group, test = own, [(g, a, 3 - t) for g, a, t in cal]
        assert not set(cal) & set(test)
    else:
        test_group, test = recs[subject, target], sorted(recs[subject, target])
    Xt, yt = stack(test_group, test)
    others = [s for s, ses in recs if ses == 1 and s != subject]
    parts = [stack(recs[s, 1], sorted(recs[s, 1]), every=2) for s in others]
    Xg, yg = np.vstack([p[0] for p in parts]), np.concatenate([p[1] for p in parts])

    def score(m):
        return f1_score(yt, m.predict(Xt), average="macro", labels=range(5), zero_division=0)

    base = score(fit(kind, Xg, yg))
    out = [(subject, pattern, 0, "genel", base)]
    for n in durations:
        Xc, yc = stack(own, cal, n / 3)
        X, y = np.vstack([Xg, Xc]), np.concatenate([yg, yc])
        w = np.concatenate([np.full(len(yg), .5 / len(yg)), np.full(len(yc), .5 / len(yc))]) * len(y)
        out += [(subject, pattern, n, "genel", base),
                (subject, pattern, n, "genel+kalib", score(fit(kind, X, y, w))),
                (subject, pattern, n, "genel+kalib (ağırlıksız)", score(fit(kind, X, y))),
                (subject, pattern, n, "kişisel", score(fit(kind, Xc, yc)))]
    return out


def summarize(rows):
    df = pd.DataFrame(rows, columns=["denek", "desen", "sn", "durum", "f1"])
    per = df.groupby(["denek", "sn", "durum"]).f1.mean().reset_index()   # önce denek içi ortalama
    agg = per.groupby(["sn", "durum"]).f1.agg(["mean", "std", "count"]).reset_index()
    return per, agg


def plot(per, agg, n, path, model):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = {"genel": "#6b7280", "genel+kalib": "#1d6fd8", "kişisel": "#d9660b"}
    names = {"genel": "Genel model (kalibrasyonsuz)", "genel+kalib": "Genel model + kalibrasyon",
             "kişisel": "Yalnızca kişisel model"}
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=160)
    for d, c in colors.items():
        a = agg[(agg.durum == d) & (agg.sn > 0)]
        for _, p in per[(per.durum == d) & (per.sn > 0)].groupby("denek"):
            if d != "genel":
                ax.plot(p.sn, p.f1, color=c, alpha=.22, lw=1)
        ax.plot(a.sn, a["mean"], color=c, lw=2.8, marker=None if d == "genel" else "o",
                ls="--" if d == "genel" else "-", label=names[d])
    ax.axhline(.2, color="#b91c1c", lw=1, ls=":", label="Rastgele tahmin (0,20)")
    ax.set(xlabel="Hareket başına kalibrasyon süresi (saniye)", ylabel="Makro F1", ylim=(0, 1),
           xticks=sorted(x for x in agg.sn.unique() if x > 0))
    ax.set_title(f"Yeni kullanıcıda kalibrasyon süresi ve başarı\nÖN SONUÇ: {n} denek, oturum içi test, {model.upper()}",
                 loc="left", fontsize=13)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=.25)
    ax.legend(frameon=False, loc="upper left", ncol=2, fontsize=9)
    fig.text(.99, .01, "Kalın çizgi: denek ortalaması. İnce çizgiler: tek tek denekler.", ha="right", fontsize=8, color="#555")
    fig.tight_layout(rect=(0, .025, 1, 1))
    fig.savefig(path)


def report(title, per, agg):
    f = lambda v: f"{v:.3f}".replace(".", ",")
    out = [f"## {title}", "", "Denekler arası ortalama ± standart sapma, makro F1.", "",
           "| Süre (sn/hareket) | " + " | ".join(METHODS) + " |", "|---|" + "---|" * len(METHODS)]
    for n in sorted(x for x in agg.sn.unique() if x > 0):
        row = agg[agg.sn == n].set_index("durum")
        out.append(f"| {n:g} | " + " | ".join(
            f(row.loc[m, "mean"]) + ("" if np.isnan(row.loc[m, "std"]) else " ± " + f(row.loc[m, "std"])) for m in METHODS) + " |")
    out += ["", "Denek başına:", "", "| Denek | Süre | " + " | ".join(METHODS) + " |", "|---|---|" + "---|" * len(METHODS)]
    for (s, n), g in per[per.sn > 0].groupby(["denek", "sn"]):
        g = g.set_index("durum").f1
        out.append(f"| {s} | {n:g} | " + " | ".join(f(g[m]) for m in METHODS) + " |")
    return out + [""]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", default=ROOT / "data")
    p.add_argument("--out", default=ROOT / "tinyml/calibration_results", type=Path)
    p.add_argument("--model", choices=["svm", "rf"], default="svm")
    p.add_argument("--imu", action="store_true", help="IMU ortalamalarını da öznitelik yap (varsayılan: yalnızca EMG)")
    p.add_argument("--durations", nargs="+", type=float, default=[1, 2, 3, 5, 10, 15])
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    if min(a.durations) < .6 or max(a.durations) > 15:
        p.error("Süreler 0,6 ile 15 sn arasında olmalı (3 kayıt x 5 sn).")

    recs = load(a.data, a.imu)
    full = {(g, x, t) for g in GESTURES for x in ANGLES for t in (1, 2)}
    subjects = sorted(s for s, ses in recs if ses == 1 and set(recs[s, 1]) == full)
    skipped = sorted({s for s, _ in recs} - set(subjects))
    recs = {k: v for k, v in recs.items() if k[0] in subjects}
    for s in subjects:  # tur = efor eşlemesi gerçekten iki ayrı efor mu
        eff = {t: {v[2] for k, v in recs[s, 1].items() if k[2] == t and k[0] != "rest"} for t in (1, 2)}
        if sorted(map(tuple, eff.values())) != [("moderate",), ("strong",)]:
            print(f"[UYARI] {s}: beklenmeyen efor dağılımı {eff}")
    print(f"Denekler: {subjects}  Atlanan: {skipped or '-'}", flush=True)
    targets = [(s, ses) for s, ses in sorted(recs) if ses > 1]
    work = [(s, q, None) for s in subjects for q in PATTERNS] + [(s, q, t) for s, t in targets for q in PATTERNS]
    res = Parallel(n_jobs=a.jobs)(delayed(job)(a.model, recs, s, q, a.durations, t) for s, q, t in work)

    a.out.mkdir(parents=True, exist_ok=True)
    tag = a.model + ("_imu" if a.imu else "")
    A = [r for w, x in zip(work, res) if w[2] is None for r in x]
    per, agg = summarize(A)
    per.assign(deney="A").to_csv(a.out / f"denek_bazinda_{tag}.csv", index=False)
    plot(per, agg, len(subjects), a.out / f"sure_basari_{tag}.png", a.model)
    lines = [f"# Kalibrasyon süresi kıyası ({tag})", "",
             f"**ÖN SONUÇ: yalnızca {len(subjects)} denek ({', '.join(subjects)}).** Genellenemez. "
             "Skorlar tek 200 ms pencere içindir, çoğunluk oyu yok.", ""]
    lines += report("Deney A: aynı oturumda, ayrı kayıtlarda test", per, agg)
    if targets:
        B = [r for w, x in zip(work, res) if w[2] is not None for r in x]
        perB, aggB = summarize(B)
        lines += report("Deney B: session_01'den kalibrasyon, session_02'de test", perB, aggB)
        lines += ["Test oturumlarının kapsamı (30 kayıt tam oturumdur): " +
                  ", ".join(f"{s} session_{t:02d}: {len(recs[s, t])} kayıt" for s, t in targets) +
                  ". Eksik oturumlar tek açı ve tek efor içerir, B yalnızca yol göstericidir.", ""]
    (a.out / f"rapor_{tag}.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"[OK] {a.out}")


if __name__ == "__main__":
    main()
