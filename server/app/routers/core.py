"""Data endpoints: teams, users, devices, sessions (workouts), raw chunks, insights."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query
from starlette.concurrency import run_in_threadpool

from .. import firebase_sync, pipeline, store
from ..ai.features import merge_frames
from ..db import connect, rows
from ..models import ChunkIn, DeviceIn, EndSessionIn, SessionIn, TeamIn, UserIn, UserPatch
from ..realtime import hub

router = APIRouter(prefix="/api/v1")


# ---------------------------------------------------------------- teams

@router.post("/teams", status_code=201, tags=["teams"])
def create_team(body: TeamIn):
    with connect() as conn:
        return store.create_team(conn, body.name, body.sport)


@router.get("/teams/{team_id}", tags=["teams"])
def get_team(team_id: str):
    with connect() as conn:
        team = store.get_team(conn, team_id)
        team["members"] = store.list_users(conn, team_id)
        return team


@router.get("/teams/{team_id}/overview", tags=["teams"])
def team_overview(team_id: str):
    """Coach view: every player's latest session, fatigue and open alerts."""
    with connect() as conn:
        store.get_team(conn, team_id)
        out = []
        for u in store.list_users(conn, team_id):
            last = store.list_sessions(conn, u["id"], limit=1)
            alerts = store.list_insights(conn, user_id=u["id"], unacknowledged=True, limit=20)
            out.append({"user": u, "last_session": last[0] if last else None,
                        "open_alerts": [a for a in alerts if a["severity"] in ("warning", "alert")]})
        return {"team_id": team_id, "players": out}


# ---------------------------------------------------------------- users & devices

@router.post("/users", status_code=201, tags=["users"])
def create_user(body: UserIn):
    with connect() as conn:
        return store.create_user(conn, body.model_dump())


@router.get("/users", tags=["users"])
def list_users(team_id: Optional[str] = None):
    with connect() as conn:
        return store.list_users(conn, team_id)


@router.get("/users/{user_id}", tags=["users"])
def get_user(user_id: str):
    with connect() as conn:
        user = store.get_user(conn, user_id)
        user["devices"] = store.list_devices(conn, user_id)
        user["baselines"] = rows(conn, "SELECT activity, n_sessions, locked, updated_at FROM baselines WHERE user_id=?",
                                 (user_id,))
        return user


@router.patch("/users/{user_id}", tags=["users"])
def patch_user(user_id: str, body: UserPatch):
    with connect() as conn:
        return store.update_user(conn, user_id, body.model_dump(exclude_unset=True))


@router.put("/users/{user_id}/devices/{side}", tags=["users"])
def put_device(user_id: str, side: str, body: DeviceIn):
    """Register an insole (sensor count, layout, calibration). New sessions snapshot this config."""
    if side not in ("L", "R"):
        raise ValueError("side must be L or R")
    data = body.model_dump()
    with connect() as conn:
        return store.upsert_device(conn, user_id, side, data)


@router.get("/users/{user_id}/insights", tags=["insights"])
def user_insights(user_id: str, kind: Optional[str] = None, unacknowledged: bool = False,
                  limit: int = Query(100, le=1000)):
    with connect() as conn:
        store.get_user(conn, user_id)
        return store.list_insights(conn, user_id=user_id, kind=kind, unacknowledged=unacknowledged, limit=limit)


@router.post("/insights/{insight_id}/ack", tags=["insights"])
def ack_insight(insight_id: str):
    with connect() as conn:
        cur = conn.execute("UPDATE insights SET acknowledged=1 WHERE id=?", (insight_id,))
        if cur.rowcount == 0:
            raise store.NotFound(f"insight {insight_id} not found")
    firebase_sync.insight_acked(insight_id)
    return {"id": insight_id, "acknowledged": True}


# ---------------------------------------------------------------- sessions

@router.post("/sessions", status_code=201, tags=["sessions"])
def create_session(body: SessionIn):
    """Start a workout. Returns the session id the app uses for every chunk."""
    data = body.model_dump()
    if data.get("layout"):
        data["layout"] = [dict(s) for s in data["layout"]]
    with connect() as conn:
        return store.create_session(conn, data)


@router.get("/sessions", tags=["sessions"])
def list_sessions(user_id: Optional[str] = None, limit: int = Query(50, le=500)):
    with connect() as conn:
        return store.list_sessions(conn, user_id, limit)


@router.get("/sessions/{session_id}", tags=["sessions"])
def get_session(session_id: str):
    with connect() as conn:
        return store.get_session(conn, session_id)


@router.delete("/sessions/{session_id}", tags=["sessions"])
def delete_session(session_id: str):
    with connect() as conn:
        store.get_session(conn, session_id)
        insight_ids = [r["id"] for r in conn.execute("SELECT id FROM insights WHERE session_id=?", (session_id,))]
        conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
    firebase_sync.session_deleted(session_id, insight_ids)
    return {"deleted": session_id}


@router.post("/sessions/{session_id}/chunks", tags=["sessions"])
async def upload_chunk(session_id: str, body: ChunkIn):
    """Upload a full buffer of frames. Idempotent per `seq`. Returns any newly analysed windows + insights."""
    frames = [f.model_dump() for f in body.frames]
    result = await run_in_threadpool(pipeline.ingest_chunk, session_id, body.seq, frames)
    if result["stored"]:
        with connect() as conn:
            user_id = store.get_session(conn, session_id)["user_id"]
        await hub.publish_ingest(user_id, result)
    return result


@router.post("/sessions/{session_id}/end", tags=["sessions"])
async def end_session(session_id: str, body: Optional[EndSessionIn] = None):
    """Close the workout: analyse remaining data, run all AI modules, return the full report."""
    body = body or EndSessionIn()
    rep = await pipeline.end_session(session_id, body.audience, body.use_llm)
    await hub.publish(f"session:{session_id}", {"type": "session_ended", "session_id": session_id,
                                                "coaching": rep.get("coaching")})
    return rep


@router.get("/sessions/{session_id}/report", tags=["sessions"])
def session_report(session_id: str):
    return pipeline.report(session_id)


@router.get("/sessions/{session_id}/windows", tags=["sessions"])
def session_windows(session_id: str, from_idx: int = 0):
    with connect() as conn:
        store.get_session(conn, session_id)
        return store.windows(conn, session_id, from_idx)


@router.get("/sessions/{session_id}/raw", tags=["sessions"])
def session_raw(session_id: str, from_ms: int = 0, to_ms: Optional[int] = None):
    """Raw frames back in columnar form: {"L": {"t": [...], "p": [[...]]}, "R": {...}}."""
    with connect() as conn:
        store.get_session(conn, session_id)
        blobs = [r["frames"] for r in rows(
            conn, "SELECT frames_json FROM raw_chunks WHERE session_id=? AND t_end_ms>=? AND t_start_ms<=? ORDER BY seq",
            (session_id, from_ms, to_ms if to_ms is not None else 2**62))]
    out = {}
    for side, (t, p) in merge_frames(blobs).items():
        sel = (t >= from_ms) & (t <= (to_ms if to_ms is not None else t.max()))
        out[side] = {"t": t[sel].astype(int).tolist(), "p": p[sel].astype(int).tolist()}
    return out
