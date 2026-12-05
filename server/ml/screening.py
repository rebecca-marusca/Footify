"""Trained gait-screening model: Parkinson's-like gait vs healthy, from 2 sensors per foot.

Data: PhysioNet "Gait in Parkinson's Disease" (gaitpdb). Each recording has 19 columns: time (s), 8 left
sensors, 8 right sensors (vertical force, N), total left, total right, at 100 Hz. File names: GaPt03_01.txt
(Pt = patient, Co = control; the part before "_" is the subject).

We sum the 8 sensors into our hardware layout (heel + forefoot), resample to 10 Hz and run the SAME feature
extractor the server uses live, so a model trained here works on our insole's windows.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np

from app.ai.features import numeric, resample, window_features
from app.ai.layout import default_layout

FS = 10.0
WINDOW_S = 10.0
# gaitpdb sensor order per foot: 1 heel, 2-3 rear midfoot, 4-5 midfoot, 6-7 forefoot, 8 toes
HEEL = [0, 1, 2]
FOREFOOT = [5, 6, 7]
# Features that leak body weight / recording setup or are constant with 2 sensors on the midline.
DROP = {"coverage", "duration_s", "sides", "steps", "load_L", "load_R", "cop_x_mean", "cop_x_L", "cop_x_R",
        "jumps", "max_flight_s", "flight_ratio"}

NAME = re.compile(r"^(?P<study>[A-Za-z]{2})(?P<group>Pt|Co)(?P<num>\d+)_(?P<trial>\d+)\.txt$")


def load_recording(path: Path, saturate_n: float | None = None) -> dict[str, np.ndarray]:
    """-> {"t": ms, "L": [n,2], "R": [n,2]} with heel/forefoot sums (optionally clipped to mimic our sensors)."""
    a = np.loadtxt(path)
    t = a[:, 0] * 1000.0
    out = {"t": t}
    for side, cols in (("L", a[:, 1:9]), ("R", a[:, 9:17])):
        p = np.stack([cols[:, HEEL].sum(1), cols[:, FOREFOOT].sum(1)], axis=1)
        if saturate_n:
            p = np.minimum(p, saturate_n)
        out[side] = p
    return out


def recording_windows(rec: dict[str, np.ndarray]) -> list[dict[str, float]]:
    layout = default_layout(2)
    t = rec["t"]
    rows = []
    ws = t[0] + 2000  # skip the first 2 s (start-up)
    while ws + WINDOW_S * 1000 <= t[-1]:
        we = ws + WINDOW_S * 1000
        sides = {}
        for side in ("L", "R"):
            _, grid_p, cov = resample(t, rec[side], ws, we, FS)
            sides[side] = grid_p
        feats = window_features(sides, {"L": layout, "R": layout}, FS, {"L": 1.0, "R": 1.0})
        rows.append({k: v for k, v in numeric(feats).items() if k not in DROP})
        ws = we
    return rows


def build_dataset(data_dir: Path, saturate_n: float | None = None):
    """-> X (DataFrame), y (1 = Parkinson's), groups (subject id)."""
    import pandas as pd

    records, y, groups = [], [], []
    files = sorted(p for p in Path(data_dir).glob("*.txt") if NAME.match(p.name))
    if not files:
        raise SystemExit(f"no gaitpdb files like GaPt03_01.txt in {data_dir}")
    for path in files:
        m = NAME.match(path.name)
        for row in recording_windows(load_recording(path, saturate_n)):
            records.append(row)
            y.append(1 if m["group"] == "Pt" else 0)
            groups.append(m["study"] + m["group"] + m["num"])
        print(f"  {path.name}: {len(records)} windows so far", end="\r")
    print()
    X = pd.DataFrame(records)
    X = X.loc[:, X.notna().mean() > 0.8]            # keep features present in most windows
    X = X.loc[:, X.std(numeric_only=True) > 1e-9]   # drop constant columns
    return X, np.array(y), np.array(groups)


def subject_scores(proba: np.ndarray, groups: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Average window probabilities per subject (one decision per person)."""
    subs = np.unique(groups)
    return (np.array([proba[groups == s].mean() for s in subs]),
            np.array([y[groups == s][0] for s in subs]))


def predict(bundle: dict[str, Any], windows: list[dict[str, Any]]) -> dict[str, Any]:
    """Use a trained bundle on server windows (features dicts). Returns mean probability + per-window."""
    import pandas as pd

    X = pd.DataFrame([numeric(w) for w in windows]).reindex(columns=bundle["features"])
    X = X.fillna(pd.Series(bundle["medians"]))
    p = bundle["model"].predict_proba(X)[:, 1]
    return {"probability": float(p.mean()), "windows": p.round(3).tolist(), "model": bundle["meta"]}
