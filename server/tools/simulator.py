"""Push synthetic insole data to a running Footify server - demo without hardware.

    python tools/simulator.py demo                      # team + Johnny: 3 baseline runs, then a fatiguing match
    python tools/simulator.py match --minutes 4 --realtime   # live stream (watch the WebSocket / app)
    python tools/simulator.py walk --user <id>
    python tools/simulator.py history --sessions 8      # walking history with growing asymmetry (health demo)

Options: --url http://127.0.0.1:8000  --sensors 4  --one-side  --api-key KEY
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "clients"))

from footify_client import FootifyClient  # noqa: E402
from synth import JUMP, RUN, STAND, WALK, fatigued, match_segments, session_frames  # noqa: E402

FS = 50.0


def stream(api: FootifyClient, user_id: str, activity_type: str, segments, args, title: str, seed: int = 0) -> dict:
    sides = ("L",) if args.one_side else ("L", "R")
    s = api.start_session(user_id, activity_type, sensor_count=args.sensors, sides=sides, title=title,
                          sample_rate_hz=FS)
    print(f"\n> session {s['id']}  ({title})")
    for seq, chunk in enumerate(session_frames(segments, args.sensors, FS, seed=seed, sides=sides)):
        res = api.upload_chunk(s["id"], seq, chunk)
        for w in res["windows"]:
            f = w["features"]
            fat = res.get("fatigue") or {}
            print(f"  [{w['t_end_ms']/1000:6.0f}s] {w['activity']:<9} cadence={f['cadence_spm'] or 0:5.0f} "
                  f"asym={f['asym_load_pct'] if f['asym_load_pct'] is not None else '-':>6} "
                  f"medial={f['cop_x_mean'] if f['cop_x_mean'] is not None else '-':>7} "
                  f"fatigue={fat.get('index') if fat.get('available') else '-'}")
        for ins in res["insights"]:
            print(f"  !! {ins['severity'].upper()} {ins['title']}: {ins['message']}")
        if args.realtime:
            time.sleep(len(chunk) / len(sides) / FS)
    rep = api.end_session(s["id"], use_llm=None if args.llm else False)
    print(f"  gait: {rep['gait']['seconds']}")
    if rep["fatigue"].get("available"):
        print(f"  fatigue: {rep['fatigue']['index']} ({rep['fatigue']['level']})")
    for a in rep["anomalies"]:
        print(f"  anomaly [{a['severity']}] {a['message']}")
    for h in rep["health"]:
        print(f"  health: {h['message']}")
    print(f"  coaching ({rep['coaching']['source']}): {rep['coaching']['message']}")
    return rep


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", choices=["demo", "walk", "run", "match", "history", "mixed"])
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--api-key")
    ap.add_argument("--user", help="existing user id (default: create one)")
    ap.add_argument("--minutes", type=float, default=3)
    ap.add_argument("--sessions", type=int, default=6)
    ap.add_argument("--sensors", type=int, default=4)
    ap.add_argument("--one-side", action="store_true", help="only a left insole")
    ap.add_argument("--realtime", action="store_true", help="send at real speed (for live demos)")
    ap.add_argument("--llm", action="store_true", help="allow Claude-phrased coaching")
    args = ap.parse_args()
    api = FootifyClient(args.url, args.api_key)
    print("server:", json.dumps(api.info()["version"]))

    def user(name: str, role: str, team_id=None) -> str:
        return args.user or api.create_user(name, role, team_id=team_id)["id"]

    sec = args.minutes * 60
    if args.scenario == "walk":
        stream(api, user("Walker", "general"), "walk", [(WALK, sec)], args, "Walk")
    elif args.scenario == "run":
        stream(api, user("Runner", "athlete"), "run", [(RUN, sec)], args, "Easy run")
    elif args.scenario == "mixed":
        stream(api, user("Mixed", "general"), "training", [(STAND, 20), (WALK, 60), (RUN, 60), (JUMP, 20), (WALK, 30)],
               args, "Mixed training")
    elif args.scenario == "match":
        stream(api, user("Johnny", "athlete"), "match", match_segments(args.minutes), args, "Match")
    elif args.scenario == "history":
        uid = user("Maria", "patient")
        for i in range(args.sessions):
            drift = i / max(1, args.sessions - 1)
            prof = replace(WALK, asym=0.04 + 0.22 * drift, medial=0.1 + 0.35 * drift)
            stream(api, uid, "walk", [(prof, 60)], args, f"Daily walk {i+1}", seed=i)
        print(json.dumps(api.health(uid), indent=2)[:3000])
    elif args.scenario == "demo":
        team = api.create_team("Footify FC", "football")
        uid = user("Johnny", "athlete", team["id"])
        for i in range(3):
            stream(api, uid, "run", [(RUN, 90)], args, f"Baseline run {i+1}", seed=i)
        stream(api, uid, "match", match_segments(args.minutes), args, "Match day", seed=42)
        print(f"\nteam id: {team['id']}   user id: {uid}")
        print(f"open {args.url}/api/v1/teams/{team['id']}/overview")


if __name__ == "__main__":
    main()
