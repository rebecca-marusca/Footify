"""Hybrid storage: mirror what the app shows into Firebase Firestore.

SQLite stays the server's working database (raw frames, windows, baselines, models). Everything the app
needs to *display* is copied to Firestore so the app can read it directly with the Firebase SDK:

    teams/{team_id}          team
    users/{user_id}          profile
    sessions/{session_id}    metadata; after /end also duration_s, gait, features, fatigue, coaching
    insights/{insight_id}    every AI output (live alerts, anomalies, fatigue, coaching, health)

Writes run on one background thread, in order, and never block or break the API. If Firebase is not
configured (no credentials / firebase-admin missing) every function is a no-op.
"""
from __future__ import annotations

import json
import logging
import math
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable

from . import config

log = logging.getLogger("footify.firebase")

_client: Any = None          # firestore.Client, or a test double
_executor: ThreadPoolExecutor | None = None
_status = "disabled"


def init() -> str:
    """Connect to Firestore if configured. Returns a status string (also shown in /api/v1/info)."""
    global _client, _executor, _status
    if _client is not None:
        return _status
    if config.FIREBASE == "off":
        _status = "disabled (FOOTIFY_FIREBASE=off)"
        return _status
    if not (config.FIREBASE_CREDENTIALS or config.FIREBASE == "on"):
        _status = "disabled (no FOOTIFY_FIREBASE_CREDENTIALS)"
        return _status
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore

        if not firebase_admin._apps:
            cred = (credentials.Certificate(config.FIREBASE_CREDENTIALS) if config.FIREBASE_CREDENTIALS
                    else credentials.ApplicationDefault())
            opts = {"projectId": config.FIREBASE_PROJECT} if config.FIREBASE_PROJECT else None
            firebase_admin.initialize_app(cred, opts)
        use_client(firestore.client())
        _status = "enabled"
    except Exception as e:  # missing package, bad key file, ...
        _status = f"error: {e}"
        log.warning("Firebase sync disabled: %s", e)
    return _status


def use_client(client: Any) -> None:
    """Install a Firestore client (or a fake one in tests)."""
    global _client, _executor, _status
    _client = client
    _executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="firebase") if client is not None else None
    _status = "enabled" if client is not None else "disabled"


def status() -> str:
    return _status


def enabled() -> bool:
    return _client is not None


def flush(timeout: float = 10.0) -> None:
    """Wait until every queued write has been sent (tests, shutdown)."""
    if _executor is not None:
        _executor.submit(lambda: None).result(timeout=timeout)


def shutdown() -> None:
    if _executor is not None:
        _executor.shutdown(wait=True)


# ---------------------------------------------------------------- conversion

def clean(value: Any) -> Any:
    """Make a value Firestore-safe: no NaN/inf, no arrays inside arrays (stored as JSON text)."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json.dumps(v, default=str) if isinstance(v, (list, tuple)) else clean(v) for v in value]
    if hasattr(value, "item"):  # numpy scalar
        return clean(value.item())
    return value


def _submit(fn: Callable[[], None], what: str) -> Future | None:
    if _executor is None:
        return None

    def run() -> None:
        try:
            fn()
        except Exception as e:  # never let Firebase break the server
            log.warning("Firebase write failed (%s): %s", what, e)

    return _executor.submit(run)


def _set(collection: str, doc_id: str, data: dict[str, Any], merge: bool = True) -> None:
    payload = clean(data)
    _submit(lambda: _client.collection(collection).document(doc_id).set(payload, merge=merge),
            f"{collection}/{doc_id}")


def _delete(collection: str, doc_id: str) -> None:
    _submit(lambda: _client.collection(collection).document(doc_id).delete(), f"delete {collection}/{doc_id}")


# ---------------------------------------------------------------- what gets mirrored

SESSION_KEYS = ("id", "user_id", "activity_type", "title", "notes", "status", "started_at", "ended_at",
                "sample_rate_hz")


def team(t: dict[str, Any]) -> None:
    if enabled():
        _set("teams", t["id"], t)


def user(u: dict[str, Any]) -> None:
    if enabled():
        _set("users", u["id"], {k: v for k, v in u.items() if k not in ("devices", "baselines")})


def session(s: dict[str, Any]) -> None:
    if enabled():
        data = {k: s.get(k) for k in SESSION_KEYS if k in s}
        data["sides"] = (s.get("config") or {}).get("sides")
        _set("sessions", s["id"], data)


def session_report(rep: dict[str, Any]) -> None:
    """After /end: the summary the app shows on the session screen (insights go to their own collection)."""
    if not enabled():
        return
    s = rep["session"]
    fat = rep.get("fatigue") or {}
    data = {k: s.get(k) for k in SESSION_KEYS if k in s}
    data.update({
        "duration_s": rep.get("duration_s"),
        "windows": rep.get("windows"),
        "detected_activity": (rep.get("gait") or {}).get("dominant"),
        "gait": rep.get("gait"),
        "features": rep.get("features"),
        "fatigue": fat,
        "fatigue_index": fat.get("index") if fat.get("available") else None,
        "coaching": rep.get("coaching"),
        "insight_ids": [i["id"] for i in rep.get("insights", [])],
    })
    _set("sessions", s["id"], data)


def session_deleted(session_id: str, insight_ids: list[str]) -> None:
    if enabled():
        _delete("sessions", session_id)
        for iid in insight_ids:
            _delete("insights", iid)


def insight(i: dict[str, Any]) -> None:
    if enabled():
        data = dict(i)
        data["acknowledged"] = bool(data.get("acknowledged"))
        _set("insights", i["id"], data)


def insight_acked(insight_id: str) -> None:
    if enabled():
        _set("insights", insight_id, {"acknowledged": True})


def resync_all() -> dict[str, int]:
    """Copy everything already in SQLite to Firestore (e.g. after enabling Firebase on an existing DB)."""
    from . import pipeline, store
    from .db import connect, rows

    if not enabled():
        raise ValueError(f"Firebase is not enabled ({_status})")
    with connect() as conn:
        teams = rows(conn, "SELECT * FROM teams")
        users = store.list_users(conn)
        sessions = rows(conn, "SELECT * FROM sessions")
        insights = rows(conn, "SELECT * FROM insights")
    for t in teams:
        team(t)
    for u in users:
        user(u)
    for s in sessions:
        if s["status"] == "ended":
            session_report(pipeline.report(s["id"]))
        else:
            session(s)
    for i in insights:
        insight(i)
    return {"teams": len(teams), "users": len(users), "sessions": len(sessions), "insights": len(insights)}
