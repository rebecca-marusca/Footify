"""Database reads/writes used by the routers and the pipeline."""
from __future__ import annotations

import sqlite3
from typing import Any

from . import firebase_sync
from .ai.layout import default_layout, validate_layout
from .db import dumps, new_id, now_iso, one, rows


class NotFound(Exception):
    pass


# ---------------------------------------------------------------- teams / users

def create_team(conn: sqlite3.Connection, name: str, sport: str | None) -> dict[str, Any]:
    tid = new_id()
    conn.execute("INSERT INTO teams(id, name, sport, created_at) VALUES (?,?,?,?)", (tid, name, sport, now_iso()))
    team = get_team(conn, tid)
    firebase_sync.team(team)
    return team


def get_team(conn: sqlite3.Connection, team_id: str) -> dict[str, Any]:
    team = one(conn, "SELECT * FROM teams WHERE id=?", (team_id,))
    if not team:
        raise NotFound(f"team {team_id} not found")
    return team


USER_FIELDS = ("name", "role", "team_id", "birth_year", "weight_kg", "height_cm", "shoe_size_eu", "dominant_foot")


def create_user(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    uid = data.get("id") or new_id()
    cols = [k for k in USER_FIELDS if data.get(k) is not None]
    conn.execute(
        f"INSERT INTO users(id, {', '.join(cols)}, created_at) VALUES (?, {', '.join('?' * len(cols))}, ?)",
        (uid, *[data[k] for k in cols], now_iso()),
    )
    user = get_user(conn, uid)
    firebase_sync.user(user)
    return user


def update_user(conn: sqlite3.Connection, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
    get_user(conn, user_id)
    cols = [k for k in USER_FIELDS if k in data]
    if cols:
        conn.execute(f"UPDATE users SET {', '.join(f'{c}=?' for c in cols)} WHERE id=?",
                     (*[data[c] for c in cols], user_id))
    user = get_user(conn, user_id)
    firebase_sync.user(user)
    return user


def get_user(conn: sqlite3.Connection, user_id: str) -> dict[str, Any]:
    user = one(conn, "SELECT * FROM users WHERE id=?", (user_id,))
    if not user:
        raise NotFound(f"user {user_id} not found")
    return user


def list_users(conn: sqlite3.Connection, team_id: str | None = None) -> list[dict[str, Any]]:
    if team_id:
        return rows(conn, "SELECT * FROM users WHERE team_id=? ORDER BY name", (team_id,))
    return rows(conn, "SELECT * FROM users ORDER BY created_at")


# ---------------------------------------------------------------- devices

def upsert_device(conn: sqlite3.Connection, user_id: str, side: str, data: dict[str, Any]) -> dict[str, Any]:
    get_user(conn, user_id)
    count = int(data["sensor_count"])
    layout = validate_layout(data["layout"], count) if data.get("layout") else default_layout(count)
    calibration = data.get("calibration")
    conn.execute(
        """INSERT INTO devices(user_id, side, hardware_id, firmware, sensor_count, layout_json, calibration_json, updated_at)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(user_id, side) DO UPDATE SET hardware_id=excluded.hardware_id, firmware=excluded.firmware,
             sensor_count=excluded.sensor_count, layout_json=excluded.layout_json,
             calibration_json=excluded.calibration_json, updated_at=excluded.updated_at""",
        (user_id, side, data.get("hardware_id"), data.get("firmware"), count, dumps(layout),
         dumps(calibration) if calibration else None, now_iso()),
    )
    return one(conn, "SELECT * FROM devices WHERE user_id=? AND side=?", (user_id, side))  # type: ignore[return-value]


def list_devices(conn: sqlite3.Connection, user_id: str) -> list[dict[str, Any]]:
    return rows(conn, "SELECT * FROM devices WHERE user_id=? ORDER BY side", (user_id,))


# ---------------------------------------------------------------- sessions

def create_session(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    user_id = data["user_id"]
    get_user(conn, user_id)
    devices = {d["side"]: d for d in list_devices(conn, user_id)}
    sides = data.get("sides") or ["L", "R"]
    count = data.get("sensor_count")
    cfg: dict[str, Any] = {"sides": sides, "sensor_count": {}, "layouts": {}, "calibration": {}}
    for side in sides:
        dev = devices.get(side)
        if dev and (count is None or dev["sensor_count"] == count):
            cfg["sensor_count"][side] = dev["sensor_count"]
            cfg["layouts"][side] = dev["layout"]
            cfg["calibration"][side] = dev["calibration"]
        else:
            if count is None:
                raise ValueError(f"no device registered for side {side}: send sensor_count")
            cfg["sensor_count"][side] = count
            cfg["layouts"][side] = validate_layout(data["layout"], count) if data.get("layout") else default_layout(count)
            cfg["calibration"][side] = None
    sid = new_id()
    started = data.get("started_at") or now_iso()
    conn.execute(
        """INSERT INTO sessions(id, user_id, activity_type, title, status, started_at, sample_rate_hz, config_json,
                                notes, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (sid, user_id, data.get("activity_type") or "free", data.get("title"), "active", started,
         float(data.get("sample_rate_hz") or 50), dumps(cfg), data.get("notes"), now_iso()),
    )
    session = get_session(conn, sid)
    firebase_sync.session(session)
    return session


def get_session(conn: sqlite3.Connection, session_id: str) -> dict[str, Any]:
    s = one(conn, "SELECT * FROM sessions WHERE id=?", (session_id,))
    if not s:
        raise NotFound(f"session {session_id} not found")
    return s


def list_sessions(conn: sqlite3.Connection, user_id: str | None, limit: int = 50) -> list[dict[str, Any]]:
    sql = """SELECT s.id, s.user_id, s.activity_type, s.title, s.status, s.started_at, s.ended_at,
                    s.last_seq, ss.activity AS detected_activity, ss.duration_s,
                    json_extract(ss.fatigue_json, '$.index') AS fatigue_index
             FROM sessions s LEFT JOIN session_summaries ss ON ss.session_id = s.id"""
    if user_id:
        return rows(conn, sql + " WHERE s.user_id=? ORDER BY s.started_at DESC, s.rowid DESC LIMIT ?", (user_id, limit))
    return rows(conn, sql + " ORDER BY s.started_at DESC, s.rowid DESC LIMIT ?", (limit,))


def windows(conn: sqlite3.Connection, session_id: str, from_idx: int = 0) -> list[dict[str, Any]]:
    return rows(conn, "SELECT * FROM window_features WHERE session_id=? AND window_idx>=? ORDER BY window_idx",
                (session_id, from_idx))


def summaries(conn: sqlite3.Connection, user_id: str, activity: str | None = None) -> list[dict[str, Any]]:
    if activity:
        return rows(conn, "SELECT * FROM session_summaries WHERE user_id=? AND activity=? ORDER BY started_at, rowid",
                    (user_id, activity))
    return rows(conn, "SELECT * FROM session_summaries WHERE user_id=? ORDER BY started_at, rowid", (user_id,))


# ---------------------------------------------------------------- baselines

def get_baseline(conn: sqlite3.Connection, user_id: str, activity: str) -> dict[str, Any] | None:
    return one(conn, "SELECT * FROM baselines WHERE user_id=? AND activity=?", (user_id, activity))


def save_baseline(conn: sqlite3.Connection, user_id: str, activity: str, features: dict[str, Any],
                  session_ids: list[str], locked: bool) -> dict[str, Any]:
    conn.execute(
        """INSERT INTO baselines(user_id, activity, features_json, session_ids_json, n_sessions, locked, updated_at)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(user_id, activity) DO UPDATE SET features_json=excluded.features_json,
             session_ids_json=excluded.session_ids_json, n_sessions=excluded.n_sessions,
             locked=excluded.locked, updated_at=excluded.updated_at""",
        (user_id, activity, dumps(features), dumps(session_ids), len(session_ids), int(locked), now_iso()),
    )
    return get_baseline(conn, user_id, activity)  # type: ignore[return-value]


# ---------------------------------------------------------------- insights

def add_insight(conn: sqlite3.Connection, *, user_id: str, kind: str, code: str, title: str, message: str,
                severity: str = "info", session_id: str | None = None, data: Any = None,
                t_ms: int | None = None) -> dict[str, Any]:
    iid = new_id()
    conn.execute(
        """INSERT INTO insights(id, user_id, session_id, kind, severity, code, title, message, data_json, t_ms, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (iid, user_id, session_id, kind, severity, code, title, message,
         dumps(data) if data is not None else None, t_ms, now_iso()),
    )
    insight = one(conn, "SELECT * FROM insights WHERE id=?", (iid,))
    firebase_sync.insight(insight)  # type: ignore[arg-type]
    return insight  # type: ignore[return-value]


def list_insights(conn: sqlite3.Connection, *, user_id: str | None = None, session_id: str | None = None,
                  kind: str | None = None, unacknowledged: bool = False, limit: int = 100) -> list[dict[str, Any]]:
    where, params = [], []
    if user_id:
        where.append("user_id=?"); params.append(user_id)
    if session_id:
        where.append("session_id=?"); params.append(session_id)
    if kind:
        where.append("kind=?"); params.append(kind)
    if unacknowledged:
        where.append("acknowledged=0")
    sql = "SELECT * FROM insights" + (f" WHERE {' AND '.join(where)}" if where else "")
    return rows(conn, sql + " ORDER BY created_at DESC, rowid DESC LIMIT ?", (*params, limit))


# ---------------------------------------------------------------- key/value

def kv_get(conn: sqlite3.Connection, key: str) -> Any:
    r = one(conn, "SELECT value_json FROM kv WHERE key=?", (key,))
    return r["value"] if r else None


def kv_set(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute("INSERT INTO kv(key, value_json, updated_at) VALUES (?,?,?) "
                 "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at",
                 (key, dumps(value), now_iso()))
