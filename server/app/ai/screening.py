"""Trained gait screening (Parkinson's-like walking pattern vs healthy) on a recorded session.

The model (models/screening.joblib) was trained by tools/train_screening.py on PhysioNet gaitpdb, with
features computed at ml.screening.FS (10 Hz) from 2 channels per foot (heel, forefoot). To get the same
numbers here we rebuild features from the stored RAW frames at that rate and in that layout - the live
pipeline's 50 Hz features would give the model inputs it never saw. Only walking windows are scored
(the training data is walking only). A screening hint, not a diagnosis.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np

from .. import config, store
from ..db import connect, rows
from .features import calibrate, merge_frames, resample, window_features
from .layout import default_layout

log = logging.getLogger("footify.screening")

MODEL_PATH = config.SERVER_DIR / "models" / "screening.joblib"
DISCLAIMER = ("Screening hint from a research model (PhysioNet gait data), not a medical diagnosis. "
              "If you have concerns, talk to a doctor or physiotherapist.")
# Only these classes are allowed inside the model file; anything else is refused before it can run.
_SAFE_MODULES = ("sklearn.", "numpy", "joblib.numpy_pickle", "_codecs", "collections", "copyreg", "builtins")
_UNSAFE_BUILTINS = {"eval", "exec", "compile", "open", "getattr", "__import__", "input", "breakpoint"}

_bundle: dict[str, Any] | None = None
_error: str | None = None


def _safe_load(path: Path) -> dict[str, Any]:
    import joblib
    from joblib import numpy_pickle as npk

    class Guarded(npk.NumpyUnpickler):
        def find_class(self, module: str, name: str):  # type: ignore[override]
            if not module.startswith(_SAFE_MODULES) or (module == "builtins" and name in _UNSAFE_BUILTINS):
                raise ValueError(f"model file references {module}.{name}, refusing to load it")
            return super().find_class(module, name)

    original = npk.NumpyUnpickler
    npk.NumpyUnpickler = Guarded
    try:
        return joblib.load(path)
    finally:
        npk.NumpyUnpickler = original


def model() -> dict[str, Any] | None:
    """The loaded model bundle, or None (see status())."""
    global _bundle, _error
    if _bundle is None and _error is None:
        if not MODEL_PATH.exists():
            _error = f"no model at {MODEL_PATH}"
        else:
            try:
                _bundle = _safe_load(MODEL_PATH)
            except ImportError:
                _error = "install the training packages: pip install -r ml/requirements.txt"
            except Exception as e:
                _error = f"model could not be loaded: {e}"
        if _error:
            log.warning("screening model unavailable: %s", _error)
    return _bundle


def status() -> dict[str, Any]:
    b = model()
    return {"available": b is not None, "reason": _error,
            "report": (b or {}).get("meta", {}).get("report")}


def _two_channel(p: np.ndarray, layout: list[dict[str, Any]]) -> np.ndarray:
    """Any sensor layout -> [heel, forefoot] like the training data (midfoot sensors are left out)."""
    regions = [s.get("region") for s in layout]
    heel = [i for i, r in enumerate(regions) if r == "heel"]
    front = [i for i, r in enumerate(regions) if r in ("forefoot", "toes")]
    out = np.zeros((p.shape[0], 2))
    if heel:
        out[:, 0] = p[:, heel].sum(1)
    if front:
        out[:, 1] = p[:, front].sum(1)
    return out


def screen_session(session_id: str) -> dict[str, Any]:
    from ml.screening import FS, predict  # noqa: PLC0415 - optional training dependency

    bundle = model()
    if bundle is None:
        return {"available": False, "reason": _error, "disclaimer": DISCLAIMER}
    with connect() as conn:
        session = store.get_session(conn, session_id)
        walking = [w for w in store.windows(conn, session_id) if w["activity"] == "walking"]
        blobs = [r["frames"] for r in rows(conn, "SELECT frames_json FROM raw_chunks WHERE session_id=? ORDER BY seq",
                                           (session_id,))]
    if not walking:
        return {"available": False, "reason": "no walking detected in this session (the model only scores walking)",
                "disclaimer": DISCLAIMER}
    cfg = session["config"]
    data = merge_frames(blobs)
    lay2 = default_layout(2)
    feats = []
    for w in walking:
        sides = {}
        for side, (t, p) in data.items():
            p = _two_channel(calibrate(p, cfg["calibration"].get(side)), cfg["layouts"][side])
            sel = (t >= w["t_start_ms"] - 1000) & (t <= w["t_end_ms"] + 1000)
            if sel.sum() >= 2:
                _, grid, cov = resample(t[sel], p[sel], w["t_start_ms"], w["t_end_ms"], FS)
                if cov > 0.5:
                    sides[side] = grid
        if len(sides) == 2:  # the model was trained on both feet
            feats.append(window_features(sides, {"L": lay2, "R": lay2}, FS, {"L": 1.0, "R": 1.0}))
    if not feats:
        return {"available": False, "reason": "both insoles are needed for screening", "disclaimer": DISCLAIMER}
    result = predict(bundle, feats)
    prob = result["probability"]
    return {
        "available": True,
        "probability": round(prob, 3),
        "result": "pattern resembling Parkinson's gait" if prob >= 0.5 else "no Parkinson's-like pattern",
        "level": "elevated" if prob >= 0.65 else "borderline" if prob >= 0.5 else "low",
        "windows_scored": len(feats),
        "window_probabilities": result["windows"],
        "sample_rate_hz": FS,
        "model": {"name": bundle["meta"].get("name"), "dataset": bundle["meta"].get("dataset"),
                  "report": bundle["meta"].get("report")},
        "disclaimer": DISCLAIMER,
    }
