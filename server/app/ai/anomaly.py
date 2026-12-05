"""AI #2 - Anomaly detection: deviations from the user's personal baseline.

Baseline = mean/std of each feature over the user's reference sessions of the same activity
(automatically the first N sessions, or set explicitly). A feature is anomalous when its
robust z-score passes the threshold. Absolute biomechanical limits are also checked so the
system is useful before a baseline exists.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from .features import FEATURE_INFO

BASELINE_FEATURES = ["cadence_spm", "stance_time_s", "stance_cv", "stride_cv", "asym_load_pct",
                     "asym_stance_pct", "cop_x_mean", "cop_x_L", "cop_x_R", "cop_y_mean",
                     "heel_frac", "midfoot_frac", "forefoot_frac", "loading_rate", "push_off_rate",
                     "flight_ratio", "double_support_ratio", "cop_sway"]

# Minimum std so that a very consistent baseline doesn't flag noise.
STD_FLOOR = {
    "cadence_spm": 3.0, "stance_time_s": 0.015, "stance_cv": 0.015, "stride_cv": 0.015,
    "asym_load_pct": 3.0, "asym_stance_pct": 2.0, "cop_x_mean": 0.03, "cop_x_L": 0.03,
    "cop_x_R": 0.03, "cop_y_mean": 0.02, "heel_frac": 0.02, "midfoot_frac": 0.02,
    "forefoot_frac": 0.02, "loading_rate": 0.5, "push_off_rate": 0.5, "flight_ratio": 0.02,
    "double_support_ratio": 0.02, "cop_sway": 0.05,
}
Z_WARN, Z_ALERT = 2.5, 4.0

# Features that only mean something in a given context.
STATIC_ONLY = {"cop_sway"}                      # balance metric: standing only
MOVING_ONLY = {"cadence_spm", "stance_time_s", "stance_cv", "stride_cv", "asym_stance_pct",
               "loading_rate", "push_off_rate", "flight_ratio", "double_support_ratio"}


def relevant(feature: str, activity: str | None) -> bool:
    if activity is None:
        return True
    if activity == "standing":
        return feature not in MOVING_ONLY
    return feature not in STATIC_ONLY

# (feature, low, high, severity, code, title) - checked without any baseline.
ABSOLUTE_LIMITS = [
    ("asym_load_pct", -20, 20, "alert", "ASYMMETRY_HIGH", "Strong left/right load imbalance"),
    ("asym_load_pct", -12, 12, "warning", "ASYMMETRY", "Left/right load imbalance"),
    ("asym_stance_pct", -10, 10, "warning", "CONTACT_ASYMMETRY", "Uneven ground-contact time"),
    ("cop_x_mean", -0.35, 0.30, "warning", "MEDIOLATERAL_SHIFT", "Load shifted to the edge of the foot"),
    ("stance_cv", None, 0.10, "warning", "IRREGULAR_STEPS", "Irregular step timing"),
]


def build_baseline(feature_sets: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    out = {}
    for k in BASELINE_FEATURES:
        vals = np.array([f[k] for f in feature_sets if isinstance(f.get(k), (int, float))], dtype=float)
        if len(vals) == 0:
            continue
        out[k] = {"mean": round(float(vals.mean()), 5),
                  "std": round(float(max(vals.std(ddof=1) if len(vals) > 1 else 0.0, STD_FLOOR.get(k, 1e-3))), 5),
                  "n": int(len(vals))}
    return out


def _direction(feature: str, delta: float) -> str:
    if feature.startswith("asym"):
        return "more load on the left" if delta > 0 else "more load on the right"
    if feature.startswith("cop_x"):
        return "towards the inside (medial)" if delta > 0 else "towards the outside (lateral)"
    if feature == "cop_y_mean":
        return "towards the toes" if delta > 0 else "towards the heel"
    return "higher" if delta > 0 else "lower"


def compare(features: dict[str, Any], baseline: dict[str, dict[str, float]] | None,
            activity: str | None = None, limit: int | None = None) -> list[dict[str, Any]]:
    """Return findings, most severe first. `activity` drops features meaningless for it."""
    findings: list[dict[str, Any]] = []
    seen_codes: set[str] = set()

    for feat, lo, hi, sev, code, title in ABSOLUTE_LIMITS:
        v = features.get(feat)
        if not isinstance(v, (int, float)) or code in seen_codes:
            continue
        if code == "ASYMMETRY" and "ASYMMETRY_HIGH" in seen_codes:
            continue
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            seen_codes.add(code)
            findings.append({
                "code": code, "severity": sev, "feature": feat, "value": round(float(v), 3),
                "title": title, "source": "absolute",
                "message": f"{FEATURE_INFO.get(feat, feat).capitalize()} is {v:+.1f}"
                           f"{'%' if feat.startswith('asym') else ''} ({_direction(feat, v)}).",
            })

    if baseline:
        for feat, ref in baseline.items():
            if not relevant(feat, activity):
                continue
            v = features.get(feat)
            if not isinstance(v, (int, float)):
                continue
            z = (float(v) - ref["mean"]) / max(ref["std"], STD_FLOOR.get(feat, 1e-3))
            if abs(z) < Z_WARN:
                continue
            delta = float(v) - ref["mean"]
            pct = (delta / abs(ref["mean"]) * 100) if abs(ref["mean"]) > 1e-6 else None
            change = f"{pct:+.0f}%" if pct is not None and not feat.startswith(("asym", "cop")) else f"{delta:+.3g}"
            findings.append({
                "code": f"DEVIATION_{feat.upper()}",
                "severity": "alert" if abs(z) >= Z_ALERT else "warning",
                "feature": feat, "value": round(float(v), 4), "baseline_mean": ref["mean"],
                "z": round(z, 2), "change": change, "source": "baseline",
                "title": f"Unusual {FEATURE_INFO.get(feat, feat)}",
                "message": f"{FEATURE_INFO.get(feat, feat).capitalize()} is {change} vs your baseline "
                           f"({_direction(feat, delta)}, z={z:+.1f}).",
            })

    # drop redundant findings: per-foot medial shift when the overall one fires,
    # absolute asymmetry when the personal-baseline version fires
    codes = {f["code"] for f in findings}
    drop = set()
    if "DEVIATION_COP_X_MEAN" in codes:
        drop |= {"DEVIATION_COP_X_L", "DEVIATION_COP_X_R"}
    if "DEVIATION_ASYM_LOAD_PCT" in codes:
        drop |= {"ASYMMETRY", "ASYMMETRY_HIGH"}
    findings = [f for f in findings if f["code"] not in drop]
    order = {"alert": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda x: (order[x["severity"]], -abs(x.get("z") or 0)))
    return findings[:limit] if limit else findings
