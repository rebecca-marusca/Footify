"""Start the Footify server on this laptop:  python run.py  [--reload]

Prints the LAN address the phone should use. Phone and laptop must be on the same Wi-Fi
(or the phone's hotspot)."""
from __future__ import annotations

import socket
import sys

import uvicorn

from app import config


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    ip = lan_ip()
    print(f"\n  Footify server")
    print(f"  local:   http://127.0.0.1:{config.PORT}")
    print(f"  phone:   http://{ip}:{config.PORT}      <- put this in the app")
    print(f"  docs:    http://{ip}:{config.PORT}/docs")
    print(f"  live:    ws://{ip}:{config.PORT}/ws/sessions/<session_id>")
    print(f"  db:      {config.DB_PATH}\n")
    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT, reload="--reload" in sys.argv)
