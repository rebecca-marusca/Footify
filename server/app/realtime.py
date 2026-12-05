"""WebSocket fan-out: everyone watching a session (the athlete's phone, a coach's tablet)
receives window results and insights as soon as the server produces them."""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

log = logging.getLogger("footify.realtime")


class Hub:
    def __init__(self) -> None:
        self._subs: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def join(self, topic: str, ws: WebSocket) -> None:
        async with self._lock:
            self._subs[topic].add(ws)

    async def leave(self, topic: str, ws: WebSocket) -> None:
        async with self._lock:
            self._subs[topic].discard(ws)
            if not self._subs[topic]:
                self._subs.pop(topic, None)

    async def publish(self, topic: str, message: dict[str, Any]) -> None:
        dead = []
        for ws in list(self._subs.get(topic, ())):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.leave(topic, ws)

    async def publish_ingest(self, user_id: str, result: dict[str, Any]) -> None:
        """Broadcast the interesting parts of an ingest result to session + user topics."""
        sid = result["session_id"]
        for w in result.get("windows", []):
            await self.publish(f"session:{sid}", {"type": "window", "session_id": sid, **w})
        if result.get("fatigue") and result.get("windows"):
            await self.publish(f"session:{sid}", {"type": "fatigue", "session_id": sid, **result["fatigue"]})
        for ins in result.get("insights", []):
            msg = {"type": "insight", "insight": ins}
            await self.publish(f"session:{sid}", msg)
            await self.publish(f"user:{user_id}", msg)


hub = Hub()
