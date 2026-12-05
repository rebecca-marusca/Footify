"""Hybrid storage: what the server mirrors to Firestore (with an in-memory fake client)."""
from __future__ import annotations

import math

from test_end_to_end import api, ok, record  # noqa: F401  (fixture)
from synth import RUN

from app import firebase_sync


class FakeDoc:
    def __init__(self, db, col, doc_id):
        self.db, self.key = db, (col, doc_id)

    def set(self, data, merge=False):
        cur = self.db.docs.get(self.key, {}) if merge else {}
        cur.update(data)
        self.db.docs[self.key] = cur

    def delete(self):
        self.db.docs.pop(self.key, None)


class FakeCol:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def document(self, doc_id):
        return FakeDoc(self.db, self.name, doc_id)


class FakeFirestore:
    def __init__(self):
        self.docs = {}

    def collection(self, name):
        return FakeCol(self, name)

    def of(self, col):
        return {k[1]: v for k, v in self.docs.items() if k[0] == col}


def test_clean_makes_values_firestore_safe():
    out = firebase_sync.clean({"a": [[1, 2], [3]], "b": math.nan, "c": [{"x": 1.5}]})
    assert out == {"a": ["[1, 2]", "[3]"], "b": None, "c": [{"x": 1.5}]}


def test_mirror_to_firestore(api):  # noqa: F811
    fake = FakeFirestore()
    firebase_sync.use_client(fake)
    try:
        team = ok(api.post("/api/v1/teams", json={"name": "FB", "sport": "football"}), 201)
        user = ok(api.post("/api/v1/users", json={"name": "Ana", "role": "athlete", "team_id": team["id"]}), 201)
        sid, _ = record(api, user["id"], "run", [(RUN, 40)])
        rep = ok(api.post(f"/api/v1/sessions/{sid}/end", json={}))
        firebase_sync.flush()

        assert fake.of("teams")[team["id"]]["name"] == "FB"
        assert fake.of("users")[user["id"]]["team_id"] == team["id"]
        doc = fake.of("sessions")[sid]
        assert doc["status"] == "ended" and doc["user_id"] == user["id"]
        assert doc["detected_activity"] == rep["gait"]["dominant"]
        assert doc["coaching"]["message"]
        ins = fake.of("insights")
        assert {i["id"] for i in rep["insights"]} <= set(ins)
        assert all(ins[i["id"]]["session_id"] == sid for i in rep["insights"])

        iid = rep["insights"][0]["id"]
        ok(api.post(f"/api/v1/insights/{iid}/ack"))
        firebase_sync.flush()
        assert fake.of("insights")[iid]["acknowledged"] is True

        fake.docs.clear()
        counts = ok(api.post("/api/v1/firebase/resync"))
        firebase_sync.flush()
        assert counts["sessions"] >= 1 and sid in fake.of("sessions")

        ok(api.delete(f"/api/v1/sessions/{sid}"))
        firebase_sync.flush()
        assert sid not in fake.of("sessions") and iid not in fake.of("insights")
    finally:
        firebase_sync.use_client(None)
