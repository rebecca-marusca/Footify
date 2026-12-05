"""AI #5 - Long-term health monitoring across many sessions.

Looks for (a) progressive drift relative to the user's earliest sessions and (b) loading
patterns that stay outside typical ranges session after session. Patterns are mapped to
conditions they are *associated with* in the literature. This is screening support, not a
diagnosis: every finding recommends a professional assessment.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .anomaly import STD_FLOOR
from .features import FEATURE_INFO

DISCLAIMER = ("Footify highlights loading patterns, it does not diagnose. Persistent findings are a "
              "reason to talk to a physiotherapist, podiatrist or doctor.")

TRACKED = ["asym_load_pct", "asym_stance_pct", "cop_x_mean", "cop_x_L", "cop_x_R", "midfoot_frac",
           "heel_frac", "forefoot_frac", "stance_cv", "stride_cv", "cadence_spm", "stance_time_s",
           "loading_rate", "cop_sway"]

# Persistent patterns: (feature, predicate, code, title, association)
PATTERNS = [
    ("cop_x_mean", lambda v: v > 0.20, "PERSISTENT_MEDIAL_LOADING",
     "Persistent inside-of-foot loading",
     "pattern often seen with overpronation / flattened arches (pes planus)"),
    ("midfoot_frac", lambda v: v > 0.28, "HIGH_ARCH_CONTACT",
     "High load under the arch",
     "pattern consistent with a collapsing / flat arch (pes planus)"),
    ("cop_x_mean", lambda v: v < -0.30, "PERSISTENT_LATERAL_LOADING",
     "Persistent outside-of-foot loading",
     "pattern often seen with supination / high arches (pes cavus)"),
    ("midfoot_frac", lambda v: v < 0.04, "LOW_ARCH_CONTACT",
     "Very little load under the arch",
     "pattern consistent with a high arch (pes cavus)"),
    ("asym_load_pct", lambda v: abs(v) > 10, "PERSISTENT_ASYMMETRY",
     "Persistent left/right imbalance",
     "can be associated with leg-length difference, pelvic or spinal alignment (e.g. scoliosis) "
     "or compensation after an injury"),
    ("stride_cv", lambda v: v > 0.06, "GAIT_VARIABILITY",
     "Consistently irregular stride timing",
     "higher stride variability is linked to reduced gait stability and fall risk"),
]


def _values(summaries: list[dict[str, Any]], key: str) -> np.ndarray:
    return np.array([s["features"].get(key) if isinstance(s["features"].get(key), (int, float)) else np.nan
                     for s in summaries], dtype=float)


def analyze(summaries: list[dict[str, Any]], min_sessions: int = 4) -> dict[str, Any]:
    """summaries: session_summaries rows for one user + activity, oldest first."""
    n = len(summaries)
    result: dict[str, Any] = {"sessions_analyzed": n, "disclaimer": DISCLAIMER, "findings": [], "trends": {}}
    if n < min_sessions:
        result["status"] = f"collecting data ({n}/{min_sessions} sessions)"
        return result
    result["status"] = "ok"

    k_ref = max(2, min(5, n // 3))
    recent = min(5, n - k_ref)

    for key in TRACKED:
        v = _values(summaries, key)
        ok = ~np.isnan(v)
        if ok.sum() < min_sessions:
            continue
        x = np.arange(n)[ok]
        y = v[ok]
        slope = float(np.polyfit(x, y, 1)[0])
        ref = y[:k_ref]
        thr = max(2 * float(ref.std()), 2 * STD_FLOOR.get(key, 1e-3))
        last = y[-recent:]
        above = int((last > ref.mean() + thr).sum())
        below = int((last < ref.mean() - thr).sum())
        trend = {"slope_per_session": round(slope, 5), "early_mean": round(float(ref.mean()), 4),
                 "recent_mean": round(float(last.mean()), 4), "values": [round(float(a), 4) for a in y]}
        result["trends"][key] = trend
        persistent = max(above, below) >= max(3, int(0.6 * recent))
        if persistent and np.sign(slope) == (1 if above > below else -1):
            direction = "increasing" if above > below else "decreasing"
            result["findings"].append({
                "code": f"PROGRESSIVE_{key.upper()}", "severity": "warning", "feature": key,
                "title": f"Progressive change in {FEATURE_INFO.get(key, key)}",
                "message": f"{FEATURE_INFO.get(key, key).capitalize()} has been {direction} over your last "
                           f"{recent} sessions ({trend['early_mean']:.3g} -> {trend['recent_mean']:.3g}).",
                "recommendation": "If this continues or comes with pain, get a professional gait assessment.",
                "trend": trend,
            })

    for key, pred, code, title, assoc in PATTERNS:
        v = _values(summaries, key)[-recent - 1:]
        v = v[~np.isnan(v)]
        if len(v) >= 3 and sum(pred(a) for a in v) >= max(3, int(0.7 * len(v))):
            result["findings"].append({
                "code": code, "severity": "warning", "feature": key, "title": title,
                "message": f"{title} in {sum(pred(a) for a in v)} of your last {len(v)} sessions "
                           f"(mean {float(np.mean(v)):.3g}{'%' if key.startswith('asym') else ''}). Possible association: {assoc}.",
                "recommendation": "Worth showing to a physiotherapist or podiatrist - they can confirm it with a clinical exam.",
            })
    return result
