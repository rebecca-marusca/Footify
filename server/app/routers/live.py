"""WebSocket endpoints.

/ws/sessions/{id}  - stream chunks in AND receive live window/fatigue/insight events.
/ws/users/{id}     - receive every insight for a user (e.g. a coach dashboard or notifications).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from .. import config, pipeline, store
from ..db import connect
from ..models import ChunkIn
from ..realtime import hub

router = APIRouter()
log = logging.getLogger("footify.ws")


def _authorised(ws: WebSocket) -> bool:
    if not config.API_KEY:
        return True
    return ws.headers.get("x-api-key") == config.API_KEY or ws.query_params.get("api_key") == config.API_KEY


@router.websocket("/ws/sessions/{session_id}")
async def session_socket(ws: WebSocket, session_id: str):
    if not _authorised(ws):
        await ws.close(code=4401)
        return
    try:
        with connect() as conn:
            user_id = store.get_session(conn, session_id)["user_id"]
    except store.NotFound:
        await ws.close(code=4404)
        return
    await ws.accept()
    topic = f"session:{session_id}"
    await hub.join(topic, ws)
    await ws.send_json({"type": "hello", "session_id": session_id})
    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")
            if kind == "ping":
                await ws.send_json({"type": "pong"})
            elif kind == "chunk":
                try:
                    chunk = ChunkIn.model_validate(msg)
                    result = await run_in_threadpool(
                        pipeline.ingest_chunk, session_id, chunk.seq, [f.model_dump() for f in chunk.frames])
                except (ValidationError, ValueError) as e:
                    await ws.send_json({"type": "error", "seq": msg.get("seq"), "detail": str(e)})
                    continue
                await ws.send_json({"type": "chunk_ack", "seq": chunk.seq, "stored": result["stored"],
                                    "duplicate": result["duplicate"]})
                if result["stored"]:
                    await hub.publish_ingest(user_id, result)
            else:
                await ws.send_json({"type": "error", "detail": f"unknown message type {kind!r}"})
    except WebSocketDisconnect:
        pass
    finally:
        await hub.leave(topic, ws)


@router.websocket("/ws/users/{user_id}")
async def user_socket(ws: WebSocket, user_id: str):
    if not _authorised(ws):
        await ws.close(code=4401)
        return
    await ws.accept()
    topic = f"user:{user_id}"
    await hub.join(topic, ws)
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await hub.leave(topic, ws)
