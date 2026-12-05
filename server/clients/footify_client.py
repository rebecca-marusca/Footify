"""Python client for the Footify server (used by the simulator; handy for scripts and notebooks).

    from footify_client import FootifyClient
    api = FootifyClient("http://192.168.1.20:8000")
    user = api.create_user("Johnny", role="athlete")
    s = api.start_session(user["id"], "match", sensor_count=4)
    api.upload_chunk(s["id"], 0, frames)
    report = api.end_session(s["id"])
"""
from __future__ import annotations

from typing import Any, Optional

import httpx


class FootifyError(RuntimeError):
    pass


class FootifyClient:
    def __init__(self, base_url: str = "http://127.0.0.1:8000", api_key: Optional[str] = None, timeout: float = 60):
        headers = {"X-API-Key": api_key} if api_key else {}
        self.http = httpx.Client(base_url=base_url.rstrip("/"), headers=headers, timeout=timeout)

    def _req(self, method: str, path: str, **kw) -> Any:
        r = self.http.request(method, path, **kw)
        if r.status_code >= 400:
            raise FootifyError(f"{method} {path} -> {r.status_code}: {r.text}")
        return r.json()

    # meta
    def info(self) -> dict: return self._req("GET", "/api/v1/info")

    # teams / users / devices
    def create_team(self, name: str, sport: str | None = None) -> dict:
        return self._req("POST", "/api/v1/teams", json={"name": name, "sport": sport})

    def team_overview(self, team_id: str) -> dict: return self._req("GET", f"/api/v1/teams/{team_id}/overview")

    def create_user(self, name: str, role: str = "general", **fields) -> dict:
        return self._req("POST", "/api/v1/users", json={"name": name, "role": role, **fields})

    def get_user(self, user_id: str) -> dict: return self._req("GET", f"/api/v1/users/{user_id}")

    def register_device(self, user_id: str, side: str, sensor_count: int, layout=None, calibration=None, **kw) -> dict:
        body = {"sensor_count": sensor_count, "layout": layout, "calibration": calibration, **kw}
        return self._req("PUT", f"/api/v1/users/{user_id}/devices/{side}", json=body)

    # sessions
    def start_session(self, user_id: str, activity_type: str = "free", *, sensor_count: int | None = None,
                      sides=("L", "R"), title: str | None = None, **kw) -> dict:
        body = {"user_id": user_id, "activity_type": activity_type, "sensor_count": sensor_count,
                "sides": list(sides), "title": title, **kw}
        return self._req("POST", "/api/v1/sessions", json=body)

    def upload_chunk(self, session_id: str, seq: int, frames: list[dict]) -> dict:
        return self._req("POST", f"/api/v1/sessions/{session_id}/chunks", json={"seq": seq, "frames": frames})

    def end_session(self, session_id: str, audience: str | None = None, use_llm: bool | None = None) -> dict:
        return self._req("POST", f"/api/v1/sessions/{session_id}/end", json={"audience": audience, "use_llm": use_llm})

    def report(self, session_id: str) -> dict: return self._req("GET", f"/api/v1/sessions/{session_id}/report")

    def sessions(self, user_id: str) -> list: return self._req("GET", "/api/v1/sessions", params={"user_id": user_id})

    def insights(self, user_id: str, **params) -> list:
        return self._req("GET", f"/api/v1/users/{user_id}/insights", params=params)

    # AI
    def gait(self, session_id: str) -> dict: return self._req("GET", f"/api/v1/ai/sessions/{session_id}/gait")
    def anomalies(self, session_id: str) -> dict: return self._req("GET", f"/api/v1/ai/sessions/{session_id}/anomalies")
    def fatigue(self, session_id: str) -> dict: return self._req("GET", f"/api/v1/ai/sessions/{session_id}/fatigue")

    def coaching(self, session_id: str, audience: str = "athlete", use_llm: bool | None = None) -> dict:
        params = {"audience": audience}
        if use_llm is not None:
            params["use_llm"] = str(use_llm).lower()
        return self._req("GET", f"/api/v1/ai/sessions/{session_id}/coaching", params=params)

    def health(self, user_id: str, activity: str | None = None) -> dict:
        return self._req("GET", f"/api/v1/ai/users/{user_id}/health", params={"activity": activity} if activity else {})
