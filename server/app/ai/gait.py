"""AI #1 - Gait recognition: classify each window as a movement pattern.

Two layers:
  1. Biomechanical rules (work from the first second, no training data needed).
  2. A nearest-centroid model trained from labelled windows (POST /api/v1/ai/gait/train).
     When trained, its vote is blended with the rules.
"""
from __future__ import annotations

from typing import Any

import numpy as np

CLASSES = ("idle", "standing", "walking", "running", "sprinting", "jumping")

MODEL_FEATURES = ["cadence_spm", "stance_time_s", "contact_ratio", "flight_ratio",
                  "double_support_ratio", "loading_rate", "max_flight_s", "peak_norm"]


def classify_rules(f: dict[str, Any]) -> tuple[str, float, str]:
    """Return (label, confidence 0..1, reason)."""
    cadence = f.get("cadence_spm") or 0.0
    stance = f.get("stance_time_s")
    contact = f.get("contact_ratio") or 0.0
    flight = f.get("flight_ratio")
    jumps = f.get("jumps") or 0

    if contact < 0.05:
        return "idle", 0.9, "no ground contact"
    if cadence < 20:
        return "standing", 0.85, "weight on the feet without stepping"
    if jumps >= 2 and cadence < 120:
        return "jumping", 0.8, f"{jumps} flight phases longer than 250 ms"
    running = (flight is not None and flight > 0.04) or (stance is not None and stance < 0.32 and cadence >= 130)
    if running:
        if cadence >= 185 and (stance or 1) < 0.22:
            return "sprinting", 0.75, "very high cadence and short ground contact"
        return "running", 0.8 if flight is not None else 0.65, "flight phase between steps"
    if cadence >= 40:
        conf = 0.85 if (f.get("double_support_ratio") or 0) > 0.05 or flight is None else 0.6
        return "walking", conf, "alternating steps with double support"
    return "standing", 0.5, "few, irregular steps (shuffling / turning)"


# ---------------------------------------------------------------- trainable model

def _vector(f: dict[str, Any]) -> np.ndarray:
    return np.array([float(f.get(k) or 0.0) for k in MODEL_FEATURES])


def train(examples: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """Fit a standardised nearest-centroid model. examples: [(label, features)]."""
    labels = sorted({lab for lab, _ in examples})
    if len(labels) < 2:
        raise ValueError("need labelled windows from at least 2 different classes")
    X = np.stack([_vector(f) for _, f in examples])
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd[sd < 1e-6] = 1.0
    Z = (X - mu) / sd
    y = np.array([lab for lab, _ in examples])
    centroids = {lab: Z[y == lab].mean(axis=0).tolist() for lab in labels}
    # leave-one-out accuracy as a quick quality indicator
    correct = 0
    for i in range(len(Z)):
        best = min(labels, key=lambda lab: np.linalg.norm(Z[i] - np.array(centroids[lab])))
        correct += best == y[i]
    return {
        "type": "nearest_centroid",
        "features": MODEL_FEATURES,
        "mean": mu.tolist(),
        "std": sd.tolist(),
        "centroids": centroids,
        "counts": {lab: int((y == lab).sum()) for lab in labels},
        "train_accuracy": round(correct / len(Z), 3),
    }


def predict_model(model: dict[str, Any], f: dict[str, Any]) -> tuple[str, float]:
    z = (_vector(f) - np.array(model["mean"])) / np.array(model["std"])
    dists = {lab: float(np.linalg.norm(z - np.array(c))) for lab, c in model["centroids"].items()}
    ranked = sorted(dists, key=dists.get)
    best = ranked[0]
    # softmax over negative distances as a pseudo-probability
    w = np.exp(-np.array([dists[r] for r in ranked]))
    return best, float(w[0] / w.sum())


def classify(f: dict[str, Any], model: dict[str, Any] | None = None) -> dict[str, Any]:
    label, conf, reason = classify_rules(f)
    out = {"activity": label, "confidence": round(conf, 3), "reason": reason, "source": "rules"}
    if model and label != "idle":
        m_label, m_conf = predict_model(model, f)
        if m_label == label:
            out.update(confidence=round(min(0.99, (conf + m_conf) / 2 + 0.1), 3), source="rules+model")
        elif m_conf > conf:
            out.update(activity=m_label, confidence=round(m_conf, 3), source="model",
                       reason=f"trained model (rules said {label})")
    return out


def summarize(windows: list[dict[str, Any]]) -> dict[str, Any]:
    """Seconds spent per class + dominant class for a list of window rows."""
    seconds: dict[str, float] = {}
    for w in windows:
        dur = (w["t_end_ms"] - w["t_start_ms"]) / 1000.0
        seconds[w["activity"]] = seconds.get(w["activity"], 0.0) + dur
    active = {k: v for k, v in seconds.items() if k not in ("idle",)}
    dominant = max(active or seconds or {"idle": 0}, key=(active or seconds or {"idle": 0}).get)
    total = sum(seconds.values()) or 1.0
    jumps = sum((w["features"].get("jumps") or 0) for w in windows)
    return {
        "dominant": dominant,
        "seconds": {k: round(v, 1) for k, v in seconds.items()},
        "share": {k: round(v / total, 3) for k, v in seconds.items()},
        "jumps_landings": int(jumps),
    }
