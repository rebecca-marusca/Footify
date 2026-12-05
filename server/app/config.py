"""Server settings, read from environment variables (or server/.env)."""
from __future__ import annotations

import os
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = SERVER_DIR / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

HOST = os.getenv("FOOTIFY_HOST", "0.0.0.0")
PORT = int(os.getenv("FOOTIFY_PORT", "8000"))
DB_PATH = Path(os.getenv("FOOTIFY_DB", str(SERVER_DIR / "data" / "footify.db")))
# If set, every request must send header `X-API-Key: <value>`.
API_KEY = os.getenv("FOOTIFY_API_KEY", "")

# Analysis
WINDOW_S = float(os.getenv("FOOTIFY_WINDOW_S", "10"))        # analysis window length
RESAMPLE_HZ = float(os.getenv("FOOTIFY_RESAMPLE_HZ", "50"))   # uniform grid used for features
BASELINE_SESSIONS = int(os.getenv("FOOTIFY_BASELINE_SESSIONS", "3"))

# Optional LLM phrasing for coaching. Rule-based coaching always works without it.
COACH_LLM = os.getenv("FOOTIFY_COACH_LLM", "off")  # off (algorithmic only) | auto | on
COACH_MODEL = os.getenv("FOOTIFY_COACH_MODEL", "claude-opus-5-5")

# Hybrid storage: mirror users/sessions/reports/insights to Firebase Firestore (SQLite stays the main DB).
FIREBASE = os.getenv("FOOTIFY_FIREBASE", "auto")  # auto (on if credentials are set) | on | off
# Path to the service-account JSON; server/firebase-key.json (git-ignored) is used when present.
FIREBASE_CREDENTIALS = os.getenv("FOOTIFY_FIREBASE_CREDENTIALS", "") or (
    str(SERVER_DIR / "firebase-key.json") if (SERVER_DIR / "firebase-key.json").is_file() else "")
FIREBASE_PROJECT = os.getenv("FOOTIFY_FIREBASE_PROJECT", "")
