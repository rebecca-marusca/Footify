"""End-to-end: synthetic insole data -> API -> DB -> all five AI modules.

Run:  .venv\\Scripts\\python -m pytest -q
"""
from __future__ import annotations

import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

os.environ["FOOTIFY_DB"] = str(Path(tempfile.mkdtemp()) / "test.db")
os.environ["FOOTIFY_COACH_LLM"] = "off"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from synth import JUMP, RUN, STAND, WALK, fatigued, match_segments, session_frames  # noqa: E402


@pytest.fixture(scope="module")
def api():
    with TestClient(app) as c:
        yield c


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


def record(api, user_id, activity_type, segments, seed=0, sides=("L", "R")):
    s = ok(api.post("/api/v1/sessions", json={"user_id": user_id, "activity_type": activity_type,
                                              "sensor_count": 4, "sides": list(sides)}), 201)
    results = []
    for seq, chunk in enumerate(session_frames(segments, 4, 50.0, seed=seed, sides=sides)):
        results.append(ok(api.post(f"/api/v1/sessions/{s['id']}/chunks", json={"seq": seq, "frames": chunk})))
    return s["id"], results


def test_info(api):
    info = ok(api.get("/api/v1/info"))
    assert info["window_s"] == 10 and "4" in info["default_layouts"]


def test_validation_errors(api):
    u = ok(api.post("/api/v1/users", json={"name": "V"}), 201)
    ok(api.post("/api/v1/sessions", json={"user_id": u["id"]}), 400)                 # no sensor_count / device
    s = ok(api.post("/api/v1/sessions", json={"user_id": u["id"], "sensor_count": 4}), 201)
    bad = {"seq": 0, "frames": [{"t": 0, "side": "L", "p": [1, 2]}]}
    assert "expected 4" in ok(api.post(f"/api/v1/sessions/{s['id']}/chunks", json=bad), 400)["detail"]
    ok(api.get("/api/v1/sessions/nope"), 404)


def test_gait_recognition_and_idempotency(api):
    u = ok(api.post("/api/v1/users", json={"name": "Mixed"}), 201)
    sid, results = record(api, u["id"], "training", [(STAND, 20), (WALK, 40), (RUN, 40), (JUMP, 20)])
    # re-sending a chunk is ignored
    again = ok(api.post(f"/api/v1/sessions/{sid}/chunks", json={"seq": 0, "frames": [{"t": 0, "side": "L", "p": [0] * 4}]}))
    assert again["duplicate"] is True
    rep = ok(api.post(f"/api/v1/sessions/{sid}/end", json={}))
    secs = rep["gait"]["seconds"]
    assert secs.get("standing", 0) >= 10
    assert secs.get("walking", 0) >= 30
    assert secs.get("running", 0) >= 30
    assert secs.get("jumping", 0) >= 10
    assert rep["gait"]["jumps_landings"] >= 3
    timeline = ok(api.get(f"/api/v1/ai/sessions/{sid}/gait"))["timeline"]
    assert timeline[0]["activity"] == "standing"
    raw = ok(api.get(f"/api/v1/sessions/{sid}/raw", params={"from_ms": 0, "to_ms": 1000}))
    assert len(raw["L"]["t"]) == 51  # to_ms is inclusive and len(raw["L"]["p"][0]) == 4


def test_baseline_anomaly_fatigue_coaching(api):
    team = ok(api.post("/api/v1/teams", json={"name": "FC Test"}), 201)
    u = ok(api.post("/api/v1/users", json={"name": "Johnny", "role": "athlete", "team_id": team["id"]}), 201)
    for i in range(3):
        sid, _ = record(api, u["id"], "run", [(RUN, 60)], seed=i)
        ok(api.post(f"/api/v1/sessions/{sid}/end", json={}))
    base = ok(api.get(f"/api/v1/ai/users/{u['id']}/baseline"))
    assert base and base[0]["activity"] == "running" and base[0]["n_sessions"] == 3

    sid, results = record(api, u["id"], "match", match_segments(4), seed=7)
    live = [i for r in results for i in r["insights"]]
    assert any(i["kind"] == "fatigue" for i in live), "live fatigue alert expected during the match"
    fat = ok(api.get(f"/api/v1/ai/sessions/{sid}/fatigue"))
    assert fat["available"] and fat["index"] >= 35
    assert fat["explosiveness_change_pct"] < 0
    assert any(m["feature"] == "cop_x_mean" and m["change"] > 0 for m in fat["markers"])

    rep = ok(api.post(f"/api/v1/sessions/{sid}/end", json={"audience": "coach"}))
    codes = {a["code"] for a in rep["anomalies"]}
    assert any(c.startswith("DEVIATION_") for c in codes), codes
    assert rep["coaching"]["source"] == "rules" and rep["coaching"]["tips"]
    overview = ok(api.get(f"/api/v1/teams/{team['id']}/overview"))
    assert overview["players"][0]["open_alerts"]

    c = ok(api.get(f"/api/v1/ai/sessions/{sid}/coaching", params={"audience": "athlete"}))
    assert c["message"]


def test_long_term_health(api):
    u = ok(api.post("/api/v1/users", json={"name": "Maria", "role": "patient"}), 201)
    for i in range(7):
        drift = i / 6
        prof = replace(WALK, asym=0.04 + 0.25 * drift, medial=0.1 + 0.4 * drift)
        sid, _ = record(api, u["id"], "walk", [(prof, 40)], seed=i)
        ok(api.post(f"/api/v1/sessions/{sid}/end", json={}))
    h = ok(api.get(f"/api/v1/ai/users/{u['id']}/health"))
    assert h["status"] == "ok" and h["activity"] == "walking"
    codes = {f["code"] for f in h["findings"]}
    assert "PROGRESSIVE_ASYM_LOAD_PCT" in codes, codes
    assert any(i["kind"] == "health" for i in ok(api.get(f"/api/v1/users/{u['id']}/insights")))


def test_single_insole_and_training(api):
    u = ok(api.post("/api/v1/users", json={"name": "OneSide"}), 201)
    sid, _ = record(api, u["id"], "free", [(WALK, 30), (RUN, 30)], sides=("L",))
    rep = ok(api.post(f"/api/v1/sessions/{sid}/end", json={}))
    assert {"walking", "running"} <= set(rep["gait"]["seconds"])
    ok(api.post("/api/v1/ai/gait/labels", json={"session_id": sid, "t_start_ms": 0, "t_end_ms": 30000, "label": "walking"}), 201)
    ok(api.post("/api/v1/ai/gait/labels", json={"session_id": sid, "t_start_ms": 30000, "t_end_ms": 61000, "label": "running"}), 201)
    model = ok(api.post("/api/v1/ai/gait/train"))
    assert model["train_accuracy"] >= 0.9
    ok(api.delete("/api/v1/ai/gait/model"))


def test_websocket_live_stream(api):
    u = ok(api.post("/api/v1/users", json={"name": "Live"}), 201)
    s = ok(api.post("/api/v1/sessions", json={"user_id": u["id"], "sensor_count": 4}), 201)
    with api.websocket_connect(f"/ws/sessions/{s['id']}") as ws:
        assert ws.receive_json()["type"] == "hello"
        got_window = False
        for seq, chunk in enumerate(session_frames([(WALK, 12)], 4, 50.0)):
            ws.send_json({"type": "chunk", "seq": seq, "frames": chunk})
            msg = ws.receive_json()
            assert msg["type"] == "chunk_ack" and msg["stored"]
            if seq == 5:   # chunk 5 carries data past 10 s -> the first window closes
                ev = ws.receive_json()
                assert ev["type"] == "window" and ev["activity"] == "walking"
                got_window = True
                break
        assert got_window
