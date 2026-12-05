"""Trained screening model, scored on a recorded walking session (skipped without the training packages)."""
from __future__ import annotations

import pytest

pytest.importorskip("sklearn")

from synth import WALK  # noqa: E402
from test_end_to_end import api, ok, record  # noqa: E402,F401

from app.ai import screening  # noqa: E402


def test_model_loads():
    st = screening.status()
    assert st["available"], st["reason"]


def test_screen_walking_session(api):  # noqa: F811
    u = ok(api.post("/api/v1/users", json={"name": "Walker"}), 201)
    sid, _ = record(api, u["id"], "walk", [(WALK, 60)], seed=3)
    ok(api.post(f"/api/v1/sessions/{sid}/end", json={}))
    r = ok(api.get(f"/api/v1/ai/sessions/{sid}/screening"))
    assert r["available"], r
    assert 0 <= r["probability"] <= 1 and r["windows_scored"] >= 3 and r["disclaimer"]
    assert r["sample_rate_hz"] == 10
