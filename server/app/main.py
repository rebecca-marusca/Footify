"""Footify server - FastAPI application."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import config, firebase_sync
from .ai.layout import DEFAULT_LAYOUTS
from .db import init_db
from .routers import ai, core, live
from .store import NotFound

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

API_VERSION = "1.0.0"

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    firebase_sync.init()
    yield
    firebase_sync.shutdown()


app = FastAPI(
    lifespan=lifespan,
    title="Footify server",
    version=API_VERSION,
    description="Smart-insole data store + AI (gait, anomaly, fatigue, coaching, long-term health). "
                "Contract for the app backend: docs/API.md",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def api_key_guard(request: Request, call_next):
    if config.API_KEY and request.url.path.startswith("/api/") and request.headers.get("x-api-key") != config.API_KEY:
        return JSONResponse({"detail": "missing or wrong X-API-Key"}, status_code=401)
    return await call_next(request)


@app.exception_handler(NotFound)
async def not_found(_: Request, exc: NotFound):
    return JSONResponse({"detail": str(exc)}, status_code=404)


@app.exception_handler(ValueError)
async def bad_value(_: Request, exc: ValueError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok", "version": API_VERSION}


@app.get("/api/v1/info", tags=["meta"])
def info():
    """Server capabilities the app can read at start-up."""
    from .ai.coaching import _llm_enabled
    return {
        "version": API_VERSION,
        "window_s": config.WINDOW_S,
        "resample_hz": config.RESAMPLE_HZ,
        "baseline_sessions": config.BASELINE_SESSIONS,
        "coaching_llm": _llm_enabled(),
        "default_layouts": DEFAULT_LAYOUTS,
        "auth": "X-API-Key" if config.API_KEY else None,
        "firebase": firebase_sync.status(),
    }


@app.post("/api/v1/firebase/resync", tags=["meta"])
def firebase_resync():
    """Copy all existing teams, users, sessions (with reports) and insights to Firestore."""
    return firebase_sync.resync_all()


app.include_router(core.router)
app.include_router(ai.router)
app.include_router(live.router)
