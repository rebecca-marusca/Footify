"""Feature extraction: raw pressure frames -> biomechanical features per window.

Everything downstream (gait recognition, anomaly, fatigue, coaching, health) works on the
feature dicts produced here, never on raw samples.

Units: pressure values are relative (calibrated ADC units), so every load feature is either
a ratio, a percentage or normalised by the window's own reference load.
"""
from __future__ import annotations

from typing import Any

import numpy as np

SIDES = ("L", "R")
CONTACT_ABS_MIN = 60.0     # total load (calibrated units) below which a foot is "in the air"
CONTACT_ON = 0.22          # hysteresis thresholds, fraction of the window reference load
CONTACT_OFF = 0.12
JUMP_FLIGHT_S = 0.25       # both feet off the ground at least this long -> jump + landing

# Features compared against baselines / tracked over time, with a human description.
FEATURE_INFO: dict[str, str] = {
    "cadence_spm": "cadence (steps per minute)",
    "stance_time_s": "ground contact time per step",
    "swing_time_s": "swing time per step",
    "stance_cv": "step-to-step variability of contact time",
    "stride_cv": "stride time variability",
    "flight_ratio": "share of time with both feet off the ground",
    "double_support_ratio": "share of time with both feet on the ground",
    "asym_load_pct": "left/right load asymmetry",
    "asym_stance_pct": "left/right contact-time asymmetry",
    "cop_x_mean": "medial/lateral loading (+ = inside of the foot)",
    "cop_x_L": "left foot medial/lateral loading",
    "cop_x_R": "right foot medial/lateral loading",
    "cop_y_mean": "heel/toe loading position",
    "heel_frac": "share of load on the heel",
    "midfoot_frac": "share of load on the midfoot (arch)",
    "forefoot_frac": "share of load on the forefoot",
    "loading_rate": "impact loading rate",
    "push_off_rate": "push-off rate (explosiveness proxy)",
    "cop_sway": "centre-of-pressure sway",
}


# ---------------------------------------------------------------- raw frames handling

def merge_frames(frame_blobs: list[dict[str, Any]]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Concatenate stored chunk blobs into per-side (t_ms, P[n, k]) arrays, sorted and de-duplicated."""
    acc: dict[str, tuple[list, list]] = {s: ([], []) for s in SIDES}
    for blob in frame_blobs:
        for side in SIDES:
            part = blob.get(side)
            if part and part.get("t"):
                acc[side][0].extend(part["t"])
                acc[side][1].extend(part["p"])
    out = {}
    for side, (t, p) in acc.items():
        if not t:
            continue
        t_arr = np.asarray(t, dtype=float)
        p_arr = np.asarray(p, dtype=float)
        if p_arr.ndim == 1:
            p_arr = p_arr[:, None]
        order = np.argsort(t_arr, kind="stable")
        t_arr, p_arr = t_arr[order], p_arr[order]
        keep = np.concatenate([[True], np.diff(t_arr) > 0])
        out[side] = (t_arr[keep], p_arr[keep])
    return out


def calibrate(p: np.ndarray, calibration: dict[str, Any] | None) -> np.ndarray:
    if calibration:
        k = p.shape[1]
        offset = np.asarray(calibration.get("offset") or [0] * k, dtype=float)[:k]
        gain = np.asarray(calibration.get("gain") or [1] * k, dtype=float)[:k]
        p = (p - offset) * gain
    return np.clip(p, 0, None)


def resample(t_ms: np.ndarray, p: np.ndarray, t0: float, t1: float, fs: float,
             max_gap_ms: float = 400) -> tuple[np.ndarray, np.ndarray, float]:
    """Linear interpolation onto a uniform grid. Returns (grid_ms, P, coverage 0..1)."""
    grid = np.arange(t0, t1, 1000.0 / fs)
    if len(t_ms) == 0 or len(grid) == 0:
        return grid, np.zeros((len(grid), p.shape[1] if p.ndim == 2 else 1)), 0.0
    out = np.column_stack([np.interp(grid, t_ms, p[:, j]) for j in range(p.shape[1])])
    # A grid point is "covered" when real samples exist on both sides within max_gap_ms.
    last = len(t_ms) - 1
    idx = np.searchsorted(t_ms, grid)
    left = t_ms[np.clip(idx - 1, 0, last)]
    right = t_ms[np.clip(idx, 0, last)]
    exact = right == grid
    covered = exact | ((idx > 0) & (idx <= last) & (right - left <= max_gap_ms))
    # Gaps are bridged by interpolation (no fake steps); coverage tells consumers how much was real.
    return grid, out, float(covered.mean())


# ---------------------------------------------------------------- helpers

def _hysteresis(total: np.ndarray, on: float, off: float) -> np.ndarray:
    contact = np.zeros(len(total), dtype=bool)
    state = False
    for i, v in enumerate(total):
        if not state and v >= on:
            state = True
        elif state and v < off:
            state = False
        contact[i] = state
    return contact


def _segments(mask: np.ndarray) -> list[tuple[int, int]]:
    """[start, end) index pairs where mask is True."""
    if not mask.any():
        return []
    d = np.diff(mask.astype(np.int8), prepend=0, append=0)
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def _mean(values: list[float] | np.ndarray) -> float | None:
    values = [v for v in values if v is not None and np.isfinite(v)]
    return float(np.mean(values)) if values else None


def _cv(values: list[float]) -> float | None:
    if len(values) < 3:
        return None
    m = float(np.mean(values))
    return float(np.std(values) / m) if m > 0 else None


def _sym(a: float | None, b: float | None) -> float | None:
    """Symmetry index in %, positive when a (left) is larger."""
    if a is None or b is None or (a + b) <= 0:
        return None
    return float(200.0 * (a - b) / (a + b))


def _r(v: Any, nd: int = 4) -> Any:
    if v is None:
        return None
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    v = float(v)
    return round(v, nd) if np.isfinite(v) else None


# ---------------------------------------------------------------- per-foot analysis

def _foot(p: np.ndarray, layout: list[dict[str, Any]], fs: float) -> dict[str, Any]:
    dt = 1.0 / fs
    total = p.sum(axis=1)
    ref = float(np.percentile(total, 95)) if len(total) else 0.0
    if ref < CONTACT_ABS_MIN:
        contact = np.zeros(len(total), dtype=bool)
    else:
        contact = _hysteresis(total, max(CONTACT_ON * ref, CONTACT_ABS_MIN), max(CONTACT_OFF * ref, CONTACT_ABS_MIN * 0.6))

    xs = np.array([s["x"] for s in layout], dtype=float)
    ys = np.array([s["y"] for s in layout], dtype=float)
    regions = np.array([s["region"] for s in layout])

    segs = _segments(contact)
    n = len(contact)
    complete = [(a, b) for a, b in segs if a > 0 and b < n]
    onsets = [a for a, _ in segs if a > 0]

    stance, peaks, lrates, prates = [], [], [], []
    for a, b in complete:
        seg = total[a:b]
        dur = (b - a) * dt
        if dur < 0.08:          # bounce / noise
            continue
        stance.append(dur)
        peaks.append(float(seg.max()) / ref)
        k = max(2, int(0.4 * len(seg)))
        slope = np.diff(seg) / dt / ref if len(seg) > 2 else np.array([0.0])
        lrates.append(float(slope[:k].max()) if len(slope[:k]) else 0.0)
        prates.append(float(-slope[-k:].min()) if len(slope[-k:]) else 0.0)
    swing = [(complete[i + 1][0] - complete[i][1]) * dt for i in range(len(complete) - 1)]
    strides = list(np.diff(onsets) * dt) if len(onsets) > 1 else []

    out: dict[str, Any] = {
        "contact": contact,
        "onsets": onsets,
        "ref_load": ref,
        "mean_load": float(total.mean()) if n else 0.0,
        "contact_ratio": float(contact.mean()) if n else 0.0,
        "steps": len(onsets),
        "stance": stance,
        "swing": swing,
        "strides": strides,
        "peak_norm": _mean(peaks),
        "loading_rate": _mean(lrates),
        "push_off_rate": _mean(prates),
    }

    loaded = contact & (total > 0)
    if loaded.sum() >= 3:
        pl, tl = p[loaded], total[loaded]
        cop_x = pl @ xs / tl
        cop_y = pl @ ys / tl
        out["cop_x"] = float(cop_x.mean())
        out["cop_y"] = float(cop_y.mean())
        out["cop_sway"] = float(np.hypot(np.diff(cop_x), np.diff(cop_y)).sum() / (loaded.sum() * dt))
        tsum = float(tl.sum())
        for region in ("heel", "midfoot", "forefoot", "toes"):
            sel = regions == region
            out[f"{region}_frac"] = float(pl[:, sel].sum() / tsum) if sel.any() else None
    return out


# ---------------------------------------------------------------- window features

def window_features(sides: dict[str, np.ndarray], layouts: dict[str, list[dict[str, Any]]],
                    fs: float, coverage: dict[str, float] | None = None) -> dict[str, Any]:
    """Compute features for one window.

    sides   : {"L": P[n, k], "R": P[n, k]} already calibrated and resampled at `fs` (either side optional)
    layouts : sensor layout per side
    """
    feet = {s: _foot(p, layouts[s], fs) for s, p in sides.items() if p is not None and len(p)}
    if not feet:
        return {"sides": [], "duration_s": 0.0}
    n = max(len(sides[s]) for s in feet)
    dur = n / fs
    both = len(feet) == 2

    f: dict[str, Any] = {"sides": sorted(feet), "duration_s": _r(dur, 2)}
    steps = sum(ft["steps"] for ft in feet.values())
    f["steps"] = steps if both else steps * 2
    f["cadence_spm"] = _r(f["steps"] / dur * 60.0, 1)

    stance = [v for ft in feet.values() for v in ft["stance"]]
    swing = [v for ft in feet.values() for v in ft["swing"]]
    strides = [v for ft in feet.values() for v in ft["strides"]]
    f["stance_time_s"] = _r(_mean(stance), 3)
    f["swing_time_s"] = _r(_mean(swing), 3)
    f["stance_cv"] = _r(_cv(stance))
    f["stride_cv"] = _r(_cv(strides))
    f["contact_ratio"] = _r(_mean([ft["contact_ratio"] for ft in feet.values()]))

    if both:
        cl, cr = feet["L"]["contact"], feet["R"]["contact"]
        m = min(len(cl), len(cr))
        cl, cr = cl[:m], cr[:m]
        airborne = ~cl & ~cr
        f["flight_ratio"] = _r(float(airborne.mean()))
        f["double_support_ratio"] = _r(float((cl & cr).mean()))
        # jumps: long flight phases, landing = first contact after them
        jumps = [(a, b) for a, b in _segments(airborne) if a > 0 and b < m and (b - a) / fs >= JUMP_FLIGHT_S]
        f["jumps"] = len(jumps)
        f["max_flight_s"] = _r(max(((b - a) / fs for a, b in _segments(airborne) if a > 0 and b < m), default=0.0), 3)
        L, R = feet["L"], feet["R"]
        f["asym_load_pct"] = _r(_sym(L["mean_load"], R["mean_load"]), 2)
        f["asym_stance_pct"] = _r(_sym(_mean(L["stance"]), _mean(R["stance"])), 2)
        f["asym_peak_pct"] = _r(_sym(L["peak_norm"], R["peak_norm"]), 2)
    else:
        f["flight_ratio"] = None
        f["double_support_ratio"] = None
        f["jumps"] = None
        f["max_flight_s"] = None

    for key in ("cop_x", "cop_y", "cop_sway", "heel_frac", "midfoot_frac", "forefoot_frac", "toes_frac",
                "loading_rate", "push_off_rate", "peak_norm"):
        vals = [ft.get(key) for ft in feet.values()]
        name = {"cop_x": "cop_x_mean", "cop_y": "cop_y_mean"}.get(key, key)
        f[name] = _r(_mean(vals))
    for s, ft in feet.items():
        f[f"cop_x_{s}"] = _r(ft.get("cop_x"))
        f[f"load_{s}"] = _r(ft["mean_load"], 1)
        f[f"contact_ratio_{s}"] = _r(ft["contact_ratio"])
    if coverage:
        f["coverage"] = _r(min(coverage.values()), 3)
    return f


def numeric(features: dict[str, Any], keys: list[str] | None = None) -> dict[str, float]:
    keys = keys or list(FEATURE_INFO)
    return {k: float(features[k]) for k in keys if isinstance(features.get(k), (int, float))}


def aggregate(window_list: list[dict[str, Any]]) -> dict[str, Any]:
    """Mean of numeric features over several windows (session summary)."""
    keys = sorted({k for w in window_list for k, v in w.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
    out: dict[str, Any] = {}
    for k in keys:
        vals = [w[k] for w in window_list if isinstance(w.get(k), (int, float))]
        out[k] = _r(float(np.mean(vals))) if vals else None
    out["n_windows"] = len(window_list)
    return out
