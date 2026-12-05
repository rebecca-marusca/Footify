"""AI endpoints - one group per AI implementation. These are what the app backend calls."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter

from .. import pipeline, store
from ..ai import anomaly, coaching, fatigue, gait, health
from ..db import connect, dumps, now_iso, one, rows
from ..models import BaselineIn, ClassifyIn, GaitLabelIn

router = APIRouter(prefix="/api/v1/ai")


# ---------------------------------------------------------------- 1. gait recognition

@router.post("/gait/classify", tags=["ai: gait"])
def gait_classify(body: ClassifyIn):
    """Stateless: classify any buffer of frames (nothing is stored)."""
    layout = [s.model_dump() for s in body.layout] if body.layout else None
    return pipeline.classify_frames([f.model_dump() for f in body.frames], body.sensor_count, layout)


@router.get("/sessions/{session_id}/gait", tags=["ai: gait"])
def session_gait(session_id: str):
    with connect() as conn:
        store.get_session(conn, session_id)
        ws = store.windows(conn, session_id)
    return {
        "summary": gait.summarize(ws) if ws else None,
        "timeline": [{"t_start_ms": w["t_start_ms"], "t_end_ms": w["t_end_ms"], "activity": w["activity"],
                      "confidence": w["activity_conf"], "reason": w["features"].get("gait_reason")} for w in ws],
    }


@router.post("/gait/labels", status_code=201, tags=["ai: gait"])
def gait_label(body: GaitLabelIn):
    """Label a time range of a recorded session; its windows become training examples."""
    with connect() as conn:
        session = store.get_session(conn, body.session_id)
        ws = rows(conn, "SELECT features_json FROM window_features WHERE session_id=? AND t_start_ms>=? AND t_end_ms<=?",
                  (body.session_id, body.t_start_ms, body.t_end_ms))
        if not ws:
            raise ValueError("no analysed windows fully inside that time range")
        for w in ws:
            conn.execute("INSERT INTO gait_labels(user_id, session_id, label, features_json, created_at) VALUES (?,?,?,?,?)",
                         (session["user_id"], body.session_id, body.label, dumps(w["features"]), now_iso()))
        total = one(conn, "SELECT COUNT(*) AS n FROM gait_labels")["n"]
    return {"added": len(ws), "total_examples": total}


@router.post("/gait/train", tags=["ai: gait"])
def gait_train():
    """Fit the gait model on every labelled window. Used automatically for new windows afterwards."""
    with connect() as conn:
        ex = [(r["label"], r["features"]) for r in rows(conn, "SELECT label, features_json FROM gait_labels")]
        model = gait.train(ex)
        model["trained_at"] = now_iso()
        store.kv_set(conn, pipeline.GAIT_MODEL_KEY, model)
    return {k: model[k] for k in ("type", "counts", "train_accuracy", "trained_at")}


@router.get("/gait/model", tags=["ai: gait"])
def gait_model():
    with connect() as conn:
        m = store.kv_get(conn, pipeline.GAIT_MODEL_KEY)
    return {"trained": bool(m), **({k: m[k] for k in ("counts", "train_accuracy", "trained_at")} if m else {})}


@router.delete("/gait/model", tags=["ai: gait"])
def gait_model_reset():
    with connect() as conn:
        conn.execute("DELETE FROM kv WHERE key=?", (pipeline.GAIT_MODEL_KEY,))
    return {"trained": False}


# ---------------------------------------------------------------- 2. anomaly detection

@router.get("/sessions/{session_id}/anomalies", tags=["ai: anomaly"])
def session_anomalies(session_id: str):
    """Findings for the session so far, compared with the user's baseline (live or finished)."""
    with connect() as conn:
        session = store.get_session(conn, session_id)
        ws = store.windows(conn, session_id)
        if not ws:
            return {"baseline": None, "findings": [], "per_window": []}
        g = gait.summarize(ws)
        base = store.get_baseline(conn, session["user_id"], g["dominant"])
        b = base["features"] if base else None
        from ..ai.features import aggregate
        summary = aggregate([w["features"] for w in ws if w["activity"] == g["dominant"]] or [w["features"] for w in ws])
        per_window = [{"window_idx": w["window_idx"], "t_end_ms": w["t_end_ms"],
                       "codes": [f["code"] for f in anomaly.compare(w["features"], b, w["activity"])]} for w in ws]
    return {"activity": g["dominant"],
            "baseline": {"n_sessions": base["n_sessions"], "locked": bool(base["locked"])} if base else None,
            "findings": anomaly.compare(summary, b, g["dominant"]), "per_window": per_window}


@router.get("/users/{user_id}/baseline", tags=["ai: anomaly"])
def get_baselines(user_id: str):
    with connect() as conn:
        store.get_user(conn, user_id)
        return rows(conn, "SELECT * FROM baselines WHERE user_id=?", (user_id,))


@router.post("/users/{user_id}/baseline", tags=["ai: anomaly"])
def set_baseline(user_id: str, body: BaselineIn):
    """Rebuild + lock a baseline from chosen sessions (or the last N) of one activity."""
    with connect() as conn:
        store.get_user(conn, user_id)
        return pipeline.rebuild_baseline(conn, user_id, body.activity, body.session_ids, body.last_n)


# ---------------------------------------------------------------- 3. fatigue

@router.get("/sessions/{session_id}/fatigue", tags=["ai: fatigue"])
def session_fatigue(session_id: str):
    with connect() as conn:
        store.get_session(conn, session_id)
        ws = store.windows(conn, session_id)
    result = fatigue.analyze(ws)
    result["headline"] = fatigue.headline(result)
    return result


# ---------------------------------------------------------------- 4. coaching

@router.get("/sessions/{session_id}/coaching", tags=["ai: coaching"])
async def session_coaching(session_id: str, audience: str = "athlete", use_llm: Optional[bool] = None,
                           save: bool = False):
    """Coaching feedback for a live or finished session. `save=true` stores it as an insight."""
    with connect() as conn:
        ctx = pipeline.coaching_context(conn, session_id)
    result = await coaching.coach(ctx, audience, use_llm)
    if save:
        with connect() as conn:
            store.add_insight(conn, user_id=ctx["user_id"], session_id=session_id, kind="coaching",
                              code="COACHING_ON_DEMAND", title="Coaching feedback", message=result["message"],
                              data=result)
    return result


# ---------------------------------------------------------------- 5. long-term health

@router.get("/users/{user_id}/health", tags=["ai: health"])
def user_health(user_id: str, activity: Optional[str] = None):
    """Long-term trends and persistent patterns over all finished sessions of an activity."""
    with connect() as conn:
        store.get_user(conn, user_id)
        all_s = store.summaries(conn, user_id)
        if not activity:
            counts: dict[str, int] = {}
            for s in all_s:
                counts[s["activity"]] = counts.get(s["activity"], 0) + 1
            activity = max(counts, key=counts.get) if counts else "walking"
        result = health.analyze([s for s in all_s if s["activity"] == activity])
    result["activity"] = activity
    result["sessions_by_activity"] = {a: sum(1 for s in all_s if s["activity"] == a) for a in {s["activity"] for s in all_s}}
    return result


# ---------------------------------------------------------------- trained screening model (training_ai)

@router.get("/screening/model", tags=["ai: screening"])
def screening_model():
    """Is the trained screening model loaded, and how well did it score in evaluation."""
    from ..ai import screening
    return screening.status()


@router.get("/sessions/{session_id}/screening", tags=["ai: screening"])
def session_screening(session_id: str):
    """Trained model: probability that the walking in this session resembles Parkinson's gait. Not a diagnosis."""
    from ..ai import screening
    return screening.screen_session(session_id)
