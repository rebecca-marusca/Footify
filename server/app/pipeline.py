"""Processing pipeline: chunk ingest -> windows -> live AI -> session finalisation."""
from __future__ import annotations

import sqlite3
from typing import Any

import numpy as np

from . import config, firebase_sync, store
from .ai import anomaly, coaching, fatigue, gait, health
from .ai.features import aggregate, calibrate, merge_frames, resample, window_features
from .db import connect, dumps, now_iso, one, rows

GAIT_MODEL_KEY = "gait_model"
ACTIVE = ("walking", "running", "sprinting")
MIN_FINAL_WINDOW_MS = 3000


# ---------------------------------------------------------------- ingest

def frames_to_blob(frames: list[dict[str, Any]], cfg: dict[str, Any]) -> tuple[dict[str, Any], int, int]:
    """Validate app frames [{t, side, p}] and convert to the stored columnar blob."""
    blob: dict[str, dict[str, list]] = {}
    for i, fr in enumerate(frames):
        side = fr["side"]
        if side not in cfg["sides"]:
            raise ValueError(f"frame {i}: side {side} is not part of this session ({cfg['sides']})")
        expected = cfg["sensor_count"][side]
        if len(fr["p"]) != expected:
            raise ValueError(f"frame {i}: expected {expected} pressure values for side {side}, got {len(fr['p'])}")
        part = blob.setdefault(side, {"t": [], "p": []})
        part["t"].append(int(fr["t"]))
        part["p"].append([int(v) for v in fr["p"]])
    ts = [t for part in blob.values() for t in part["t"]]
    return blob, min(ts), max(ts)


def ingest_chunk(session_id: str, seq: int, frames: list[dict[str, Any]]) -> dict[str, Any]:
    """Store a chunk (idempotent on seq) and run live analysis on any completed windows."""
    with connect() as conn:
        session = store.get_session(conn, session_id)
        if session["status"] != "active":
            raise ValueError("session already ended")
        if not frames:
            raise ValueError("chunk has no frames")
        duplicate = one(conn, "SELECT seq FROM raw_chunks WHERE session_id=? AND seq=?", (session_id, seq))
        if duplicate:
            return {"session_id": session_id, "seq": seq, "stored": False, "duplicate": True,
                    "windows": [], "insights": []}
        blob, t0, t1 = frames_to_blob(frames, session["config"])
        conn.execute(
            "INSERT INTO raw_chunks(session_id, seq, t_start_ms, t_end_ms, n_frames, frames_json, received_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (session_id, seq, t0, t1, len(frames), dumps(blob), now_iso()),
        )
        conn.execute("UPDATE sessions SET last_seq=MAX(last_seq, ?) WHERE id=?", (seq, session_id))
        new_windows = process_windows(conn, session_id, final=False)
        insights = live_insights(conn, session_id, new_windows) if new_windows else []
        fat = fatigue.analyze(store.windows(conn, session_id)) if new_windows else None
    return {
        "session_id": session_id, "seq": seq, "stored": True, "duplicate": False,
        "frames": len(frames), "t_start_ms": t0, "t_end_ms": t1,
        "windows": [_window_event(w) for w in new_windows],
        "fatigue": {k: fat.get(k) for k in ("available", "index", "level")} if fat else None,
        "insights": insights,
    }


def _window_event(w: dict[str, Any]) -> dict[str, Any]:
    f = w["features"]
    keys = ("cadence_spm", "stance_time_s", "asym_load_pct", "cop_x_mean", "cop_x_L", "cop_x_R",
            "heel_frac", "forefoot_frac", "flight_ratio", "jumps", "coverage")
    return {"window_idx": w["window_idx"], "t_start_ms": w["t_start_ms"], "t_end_ms": w["t_end_ms"],
            "activity": w["activity"], "activity_conf": w["activity_conf"],
            "features": {k: f.get(k) for k in keys}}


# ---------------------------------------------------------------- windowing

def process_windows(conn: sqlite3.Connection, session_id: str, final: bool) -> list[dict[str, Any]]:
    session = store.get_session(conn, session_id)
    cfg = session["config"]
    win_ms = int(config.WINDOW_S * 1000)
    start = int(session["processed_until_ms"])
    pad = 1000
    blobs = [r["frames"] for r in rows(conn, "SELECT frames_json FROM raw_chunks WHERE session_id=? AND t_end_ms>=? "
                                             "ORDER BY seq", (session_id, start - pad))]
    data = merge_frames(blobs)
    if not data:
        return []
    for side, (t, p) in list(data.items()):
        data[side] = (t, calibrate(p, cfg["calibration"].get(side)))

    data_end = min(t[-1] for t, _ in data.values()) if not final else max(t[-1] for t, _ in data.values())
    if start == 0 and session["processed_until_ms"] == 0:
        start = int(min(t[0] for t, _ in data.values()))  # first window starts at the first sample

    model = store.kv_get(conn, GAIT_MODEL_KEY)
    next_idx = (one(conn, "SELECT COALESCE(MAX(window_idx)+1, 0) AS n FROM window_features WHERE session_id=?",
                    (session_id,)) or {"n": 0})["n"]
    created = []
    ws = start
    while True:
        we = ws + win_ms
        if we > data_end:
            if not final or data_end - ws < MIN_FINAL_WINDOW_MS:
                break
            we = int(data_end) + 1
        sides, coverage = {}, {}
        for side, (t, p) in data.items():
            sel = (t >= ws - pad) & (t <= we + pad)
            if sel.sum() < 2:
                continue
            _, grid_p, cov = resample(t[sel], p[sel], ws, we, config.RESAMPLE_HZ)
            if cov > 0.2:
                sides[side], coverage[side] = grid_p, cov
        if sides:
            feats = window_features(sides, cfg["layouts"], config.RESAMPLE_HZ, coverage)
            g = gait.classify(feats, model)
            feats["gait_reason"] = g["reason"]
            feats["gait_source"] = g["source"]
            conn.execute(
                "INSERT OR REPLACE INTO window_features(session_id, window_idx, t_start_ms, t_end_ms, activity, "
                "activity_conf, features_json) VALUES (?,?,?,?,?,?,?)",
                (session_id, next_idx, ws, we, g["activity"], g["confidence"], dumps(feats)),
            )
            created.append({"window_idx": next_idx, "t_start_ms": ws, "t_end_ms": we, "activity": g["activity"],
                            "activity_conf": g["confidence"], "features": feats})
            next_idx += 1
        ws = we
        conn.execute("UPDATE sessions SET processed_until_ms=? WHERE id=?", (ws, session_id))
        if we > data_end:
            break
    return created


# ---------------------------------------------------------------- live AI (during the session)

def _baseline_for(conn: sqlite3.Connection, user_id: str, activity: str) -> dict[str, Any] | None:
    b = store.get_baseline(conn, user_id, activity)
    return b["features"] if b else None


def live_insights(conn: sqlite3.Connection, session_id: str, new_windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    session = store.get_session(conn, session_id)
    user_id = session["user_id"]
    all_w = store.windows(conn, session_id)
    by_idx = {w["window_idx"]: w for w in all_w}
    existing = rows(conn, "SELECT code, t_ms FROM insights WHERE session_id=?", (session_id,))
    last_t: dict[str, int] = {}
    for e in existing:
        last_t[e["code"]] = max(last_t.get(e["code"], -10**12), e["t_ms"] or 0)
    out = []

    # 2. anomaly: same finding in two consecutive windows, max one per code per minute
    for w in new_windows:
        if w["activity"] not in ACTIVE:
            continue
        prev = by_idx.get(w["window_idx"] - 1)
        if not prev or prev["activity"] != w["activity"]:
            continue
        base = _baseline_for(conn, user_id, w["activity"])
        prev_codes = {f["code"] for f in anomaly.compare(prev["features"], base, w["activity"])}
        for finding in anomaly.compare(w["features"], base, w["activity"], limit=3):
            code = finding["code"]
            if code not in prev_codes or w["t_end_ms"] - last_t.get(code, -10**12) < 60_000:
                continue
            last_t[code] = w["t_end_ms"]
            out.append(store.add_insight(conn, user_id=user_id, session_id=session_id, kind="anomaly",
                                         severity=finding["severity"], code=code, title=finding["title"],
                                         message=finding["message"], data=finding, t_ms=w["t_end_ms"]))

    # 3. fatigue: notify once when crossing moderate / high
    fat = fatigue.analyze(all_w)
    if fat.get("available"):
        for lvl, code, sev in (("moderate", "FATIGUE_MODERATE", "warning"), ("high", "FATIGUE_HIGH", "alert")):
            reached = fat["index"] >= (35 if lvl == "moderate" else 60)
            if reached and code not in last_t:
                last_t[code] = new_windows[-1]["t_end_ms"]
                out.append(store.add_insight(
                    conn, user_id=user_id, session_id=session_id, kind="fatigue", severity=sev, code=code,
                    title="Fatigue is building" if lvl == "moderate" else "High fatigue",
                    message=fatigue.headline(fat), t_ms=new_windows[-1]["t_end_ms"],
                    data={k: fat[k] for k in ("index", "level", "markers", "explosiveness_change_pct")}))
    return out


# ---------------------------------------------------------------- finalisation

def finalize_session(session_id: str) -> dict[str, Any]:
    """Synchronous part of ending a session. Returns the coaching context for the async step."""
    with connect() as conn:
        session = store.get_session(conn, session_id)
        user_id = session["user_id"]
        if session["status"] == "active":
            process_windows(conn, session_id, final=True)
            conn.execute("UPDATE sessions SET status='ended', ended_at=? WHERE id=?", (now_iso(), session_id))
        all_w = store.windows(conn, session_id)
        if not all_w:
            return {"session_id": session_id, "user_id": user_id, "empty": True}

        g = gait.summarize(all_w)
        dominant = g["dominant"]
        chosen = [w for w in all_w if w["activity"] == dominant] or all_w
        summary = aggregate([w["features"] for w in chosen])
        fat = fatigue.analyze(all_w)
        duration = (all_w[-1]["t_end_ms"] - all_w[0]["t_start_ms"]) / 1000.0
        conn.execute(
            """INSERT OR REPLACE INTO session_summaries(session_id, user_id, activity, started_at, duration_s,
                   features_json, gait_json, fatigue_json, computed_at) VALUES (?,?,?,?,?,?,?,?,?)""",
            (session_id, user_id, dominant, session["started_at"], duration, dumps(summary), dumps(g),
             dumps(fat), now_iso()),
        )

        # wipe previous session-level results so re-finalising is idempotent
        conn.execute("DELETE FROM insights WHERE session_id=? AND t_ms IS NULL", (session_id,))

        # 1. gait
        share = ", ".join(f"{k} {v*100:.0f}%" for k, v in sorted(g["share"].items(), key=lambda kv: -kv[1]))
        store.add_insight(conn, user_id=user_id, session_id=session_id, kind="gait", code="GAIT_SUMMARY",
                          title=f"Mostly {dominant}", message=f"Time per movement: {share}."
                          + (f" {g['jumps_landings']} jumps/landings detected." if g["jumps_landings"] else ""),
                          data=g)

        # 2. anomaly vs baseline (before this session is added to it)
        base_row = store.get_baseline(conn, user_id, dominant)
        base_feats = base_row["features"] if base_row else None
        anomalies = anomaly.compare(summary, base_feats, dominant)
        # drift that only shows late in the session is diluted in the session mean -> check the last third too
        if len(chosen) >= 6:
            late = aggregate([w["features"] for w in chosen[-max(2, len(chosen) // 3):]])
            seen = {a["code"] for a in anomalies}
            for a in anomaly.compare(late, base_feats, dominant):
                if a["code"] not in seen:
                    a.update(phase="late", message=f"Late in the session: {a['message'][0].lower()}{a['message'][1:]}")
                    anomalies.append(a)
        order = {"alert": 0, "warning": 1, "info": 2}
        anomalies = sorted(anomalies, key=lambda x: (order[x["severity"]], -abs(x.get("z") or 0)))[:6]
        for a in anomalies:
            store.add_insight(conn, user_id=user_id, session_id=session_id, kind="anomaly", severity=a["severity"],
                              code=a["code"], title=a["title"], message=a["message"], data=a)
        update_baseline_auto(conn, user_id, dominant)

        # 3. fatigue
        headline = fatigue.headline(fat)
        if fat.get("available"):
            store.add_insight(conn, user_id=user_id, session_id=session_id, kind="fatigue",
                              severity={"high": "alert", "moderate": "warning"}.get(fat["level"], "info"),
                              code="FATIGUE_SESSION", title=f"Fatigue: {fat['level']}", message=headline,
                              data={k: fat[k] for k in ("index", "level", "peak_index", "markers",
                                                         "explosiveness_change_pct", "timeline")})

        # 5. long-term health
        h = health.analyze(store.summaries(conn, user_id, dominant))
        new_health = []
        for finding in h["findings"]:
            conn.execute("DELETE FROM insights WHERE user_id=? AND kind='health' AND code=? AND acknowledged=0",
                         (user_id, finding["code"]))
            store.add_insight(conn, user_id=user_id, session_id=session_id, kind="health", severity="warning",
                              code=finding["code"], title=finding["title"],
                              message=f"{finding['message']} {finding['recommendation']}", data=finding)
            new_health.append(finding)

        user = store.get_user(conn, user_id)
    return {
        "session_id": session_id, "user_id": user_id, "user_name": user["name"], "role": user["role"],
        "activity": dominant, "gait": g, "features": summary, "fatigue": fat, "fatigue_headline": headline,
        "anomalies": anomalies, "health": new_health,
    }


async def end_session(session_id: str, audience: str | None = None, use_llm: bool | None = None) -> dict[str, Any]:
    from starlette.concurrency import run_in_threadpool

    ctx = await run_in_threadpool(finalize_session, session_id)
    if not ctx.get("empty"):
        aud = audience or {"athlete": "athlete", "patient": "patient"}.get(ctx["role"], "general")
        result = await coaching.coach(ctx, aud, use_llm)
        with connect() as conn:
            store.add_insight(conn, user_id=ctx["user_id"], session_id=session_id, kind="coaching",
                              code="COACHING_SESSION", title="Your coaching feedback", message=result["message"],
                              data=result)
    rep = await run_in_threadpool(report, session_id)
    firebase_sync.session_report(rep)
    return rep


def coaching_context(conn: sqlite3.Connection, session_id: str) -> dict[str, Any]:
    """Rebuild the coaching context for an already finalised session (on-demand coaching)."""
    session = store.get_session(conn, session_id)
    summ = one(conn, "SELECT * FROM session_summaries WHERE session_id=?", (session_id,))
    user = store.get_user(conn, session["user_id"])
    all_w = store.windows(conn, session_id)
    if summ:
        g, feats, fat = summ["gait"], summ["features"], summ["fatigue"]
    else:  # live session: use what we have so far
        g = gait.summarize(all_w) if all_w else {"dominant": "unknown", "seconds": {}}
        feats = aggregate([w["features"] for w in all_w if w["activity"] == g["dominant"]]) if all_w else {}
        fat = fatigue.analyze(all_w)
    anomalies = [i["data"] for i in store.list_insights(conn, session_id=session_id, kind="anomaly")
                 if i["data"] and (summ is None or i["t_ms"] is None)]
    hl = [i["data"] for i in store.list_insights(conn, session_id=session_id, kind="health") if i["data"]]
    return {"session_id": session_id, "user_id": user["id"], "user_name": user["name"], "role": user["role"],
            "activity": g["dominant"], "gait": g, "features": feats, "fatigue": fat,
            "fatigue_headline": fatigue.headline(fat), "anomalies": anomalies, "health": hl}


# ---------------------------------------------------------------- baselines

def update_baseline_auto(conn: sqlite3.Connection, user_id: str, activity: str) -> dict[str, Any] | None:
    """Auto baseline = the user's first N sessions of this activity (unless locked)."""
    current = store.get_baseline(conn, user_id, activity)
    if current and (current["locked"] or current["n_sessions"] >= config.BASELINE_SESSIONS):
        return current
    first = store.summaries(conn, user_id, activity)[: config.BASELINE_SESSIONS]
    if not first:
        return current
    feats = anomaly.build_baseline([s["features"] for s in first])
    return store.save_baseline(conn, user_id, activity, feats, [s["session_id"] for s in first], locked=False)


def rebuild_baseline(conn: sqlite3.Connection, user_id: str, activity: str,
                     session_ids: list[str] | None, last_n: int | None) -> dict[str, Any]:
    all_s = store.summaries(conn, user_id, activity)
    if session_ids:
        chosen = [s for s in all_s if s["session_id"] in set(session_ids)]
    else:
        chosen = all_s[-(last_n or config.BASELINE_SESSIONS):]
    if not chosen:
        raise ValueError(f"no finished '{activity}' sessions to build a baseline from")
    feats = anomaly.build_baseline([s["features"] for s in chosen])
    return store.save_baseline(conn, user_id, activity, feats, [s["session_id"] for s in chosen], locked=True)


# ---------------------------------------------------------------- reports

def report(session_id: str) -> dict[str, Any]:
    with connect() as conn:
        session = store.get_session(conn, session_id)
        summ = one(conn, "SELECT * FROM session_summaries WHERE session_id=?", (session_id,))
        ins = store.list_insights(conn, session_id=session_id, limit=500)
        all_w = store.windows(conn, session_id)
    coaching_row = next((i for i in ins if i["kind"] == "coaching"), None)
    return {
        "session": {k: session[k] for k in ("id", "user_id", "activity_type", "title", "status", "started_at",
                                             "ended_at", "last_seq")},
        "duration_s": summ["duration_s"] if summ else None,
        "gait": summ["gait"] if summ else (gait.summarize(all_w) if all_w else None),
        "features": summ["features"] if summ else None,
        "fatigue": summ["fatigue"] if summ else fatigue.analyze(all_w),
        "anomalies": [i for i in ins if i["kind"] == "anomaly" and i["t_ms"] is None],
        "live_alerts": sorted([i for i in ins if i["t_ms"] is not None], key=lambda i: i["t_ms"]),
        "health": [i for i in ins if i["kind"] == "health"],
        "coaching": coaching_row["data"] if coaching_row else None,
        "insights": ins,
        "windows": len(all_w),
    }


def classify_frames(frames: list[dict[str, Any]], sensor_count: int, layout: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Stateless gait recognition on an arbitrary buffer of frames (no DB)."""
    from .ai.layout import default_layout, validate_layout

    lay = validate_layout(layout, sensor_count) if layout else default_layout(sensor_count)
    cfg = {"sides": ["L", "R"], "sensor_count": {"L": sensor_count, "R": sensor_count}}
    blob, t0, t1 = frames_to_blob(frames, cfg)
    data = merge_frames([blob])
    with connect() as conn:
        model = store.kv_get(conn, GAIT_MODEL_KEY)
    win_ms = int(config.WINDOW_S * 1000)
    out, ws = [], t0
    while ws < t1:
        we = min(ws + win_ms, t1 + 1)
        if we - ws < MIN_FINAL_WINDOW_MS and out:
            break
        sides = {}
        for side, (t, p) in data.items():
            sel = (t >= ws) & (t < we)
            if sel.sum() >= 2:
                sides[side] = resample(t[sel], np.clip(p[sel], 0, None), ws, we, config.RESAMPLE_HZ)[1]
        if sides:
            feats = window_features(sides, {"L": lay, "R": lay}, config.RESAMPLE_HZ)
            out.append({"t_start_ms": ws, "t_end_ms": we, **gait.classify(feats, model), "features": feats})
        ws = we
    return out
