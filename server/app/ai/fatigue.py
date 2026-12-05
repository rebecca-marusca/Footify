"""AI #3 - Fatigue detection: biomechanical drift inside one session.

The first minutes of the session are the "fresh" reference. Each later window is scored on
markers known to change with neuromuscular fatigue: longer ground contact, lower cadence,
weaker push-off, harder impacts, the foot rolling inwards, growing asymmetry and less
regular steps. The weighted, clipped deviations give a 0-100 fatigue index.
"""
from __future__ import annotations

from typing import Any

import numpy as np

ACTIVE = ("walking", "running", "sprinting")

# feature: (weight, direction (+1 = fatigue raises it, -1 = lowers it), scale, relative?)
#   relative=True  -> scale is a fraction of the reference value (0.15 = 15 %)
#   relative=False -> scale is an absolute change in the feature's own units
MARKERS: dict[str, tuple[float, int, float, bool]] = {
    "push_off_rate": (0.20, -1, 0.25, True),
    "stance_time_s": (0.15, +1, 0.12, True),
    "cadence_spm":   (0.15, -1, 0.08, True),
    "cop_x_mean":    (0.15, +1, 0.08, False),
    "asym_abs":      (0.15, +1, 8.0, False),
    "loading_rate":  (0.10, +1, 0.25, True),
    "stance_cv":     (0.10, +1, 0.04, False),
}

LABELS = {
    "push_off_rate": "push-off power",
    "stance_time_s": "ground contact time",
    "cadence_spm": "cadence",
    "cop_x_mean": "inside-of-foot loading",
    "asym_abs": "left/right asymmetry",
    "loading_rate": "impact loading",
    "stance_cv": "step irregularity",
}


def _vals(f: dict[str, Any]) -> dict[str, float]:
    out = {k: float(f[k]) for k in MARKERS if isinstance(f.get(k), (int, float))}
    if isinstance(f.get("asym_load_pct"), (int, float)):
        out["asym_abs"] = abs(float(f["asym_load_pct"]))
    return out


def _mean_vals(windows: list[dict[str, Any]]) -> dict[str, float]:
    acc: dict[str, list[float]] = {}
    for w in windows:
        for k, v in _vals(w["features"]).items():
            acc.setdefault(k, []).append(v)
    return {k: float(np.mean(v)) for k, v in acc.items()}


def _score(ref: dict[str, float], cur: dict[str, float]) -> tuple[float, list[dict[str, Any]]]:
    total_w, acc, markers = 0.0, 0.0, []
    for k, (weight, sign, scale, relative) in MARKERS.items():
        if k not in ref or k not in cur:
            continue
        delta = cur[k] - ref[k]
        if relative:
            if abs(ref[k]) < 1e-6:
                continue
            norm = delta / abs(ref[k]) / scale
        else:
            norm = delta / scale
        contrib = float(np.clip(sign * norm, 0.0, 1.0))
        total_w += weight
        acc += weight * contrib
        markers.append({
            "feature": k, "label": LABELS[k], "reference": round(ref[k], 4), "current": round(cur[k], 4),
            "change_pct": round(delta / abs(ref[k]) * 100, 1) if abs(ref[k]) > 1e-6 else None,
            "change": round(delta, 4), "contribution": round(contrib, 3),
        })
    markers.sort(key=lambda m: -m["contribution"])
    return (100.0 * acc / total_w if total_w else 0.0), markers


def level(index: float) -> str:
    return "high" if index >= 60 else "moderate" if index >= 35 else "low"


def analyze(windows: list[dict[str, Any]]) -> dict[str, Any]:
    """windows: rows from window_features (with 'features', 'activity', 't_start_ms', 't_end_ms')."""
    active = [w for w in windows if w["activity"] in ACTIVE]
    if len(active) < 4:
        return {"available": False, "reason": "need at least 4 active windows (~40 s of walking/running)",
                "index": None, "timeline": []}

    # compare like with like: use the dominant moving activity
    counts: dict[str, int] = {}
    for w in active:
        counts[w["activity"]] = counts.get(w["activity"], 0) + 1
    activity = max(counts, key=counts.get)
    same = [w for w in active if w["activity"] == activity] if counts[activity] >= 4 else active

    n_ref = int(np.clip(round(len(same) * 0.2), 2, 6))
    ref = _mean_vals(same[:n_ref])

    timeline = []
    for i in range(n_ref, len(same)):
        cur = _mean_vals(same[max(n_ref, i - 1): i + 1])  # 2-window rolling mean
        idx, _ = _score(ref, cur)
        timeline.append({"t_ms": same[i]["t_end_ms"], "index": round(idx, 1)})

    current, markers = _score(ref, _mean_vals(same[-min(3, len(same) - n_ref):]))
    current = round(current, 1)

    half = len(same) // 2
    first, second = _mean_vals(same[:half]), _mean_vals(same[half:])
    halves = {k: {"first": round(first[k], 4), "second": round(second[k], 4),
                  "change_pct": round((second[k] - first[k]) / abs(first[k]) * 100, 1) if abs(first[k]) > 1e-6 else None}
              for k in first if k in second}

    return {
        "available": True,
        "activity": activity,
        "index": round(current, 1),
        "level": level(current),
        "peak_index": max((p["index"] for p in timeline), default=round(current, 1)),
        "reference_window_s": round(sum((w["t_end_ms"] - w["t_start_ms"]) for w in same[:n_ref]) / 1000, 1),
        "markers": markers,
        "timeline": timeline,
        "halves": halves,
        "explosiveness_change_pct": halves.get("push_off_rate", {}).get("change_pct"),
    }


def headline(result: dict[str, Any]) -> str:
    """One-sentence explanation in the 'look Johnny, in the second half...' style."""
    if not result.get("available"):
        return "Not enough active time yet to judge fatigue."
    top = [m for m in result["markers"] if m["contribution"] >= 0.25][:2]
    if not top:
        return f"Fatigue index {result['index']:.0f}/100 - your movement stayed consistent."
    parts = []
    for m in top:
        if m["feature"] == "cop_x_mean":
            parts.append("you started loading the inside of your foot more")
        elif m["feature"] == "asym_abs":
            parts.append(f"left/right imbalance grew by {m['change']:+.1f} points")
        elif m["change_pct"] is not None:
            parts.append(f"{m['label']} changed {m['change_pct']:+.0f}%")
    sentence = " and ".join(parts)
    exp = result.get("explosiveness_change_pct")
    tail = f"; push-off power (quick-start proxy) is {exp:+.0f}% vs the first half" if exp is not None and exp <= -5 else ""
    return f"Fatigue index {result['index']:.0f}/100: {sentence}{tail}."
