# Footify server

Stores everything the insoles record and runs the five AI implementations. The mobile app streams
chunks of raw pressure frames here and gets back live analysis, alerts and end-of-session reports.

```
insole --BLE--> app (live heatmap, CoP, buffer) --HTTP/WebSocket--> server (features + AI) --> SQLite
```

* **API contract for the app backend:** [docs/API.md](docs/API.md) (also live at `/docs`)
* **Database:** [docs/DATABASE.md](docs/DATABASE.md)
* **Clients:** [clients/footifyApi.ts](clients/footifyApi.ts) (React Native / web), [clients/footify_client.py](clients/footify_client.py)

## With the Spring Boot backend (`backend/`)

```
app --WebSocket /ws/telemetry--> backend (live heat map + balance, 10 Hz) --2 s chunks--> server (analysis)
app --GET /api/v1/analysis/*--> backend (memory + 30 s cache) --only on cache miss--> server
```

The app talks only to the backend. The backend draws the heat map itself and forwards the readings to this
server in 2-second chunks. It caches the answers, so the server is never asked for the same data twice:

| backend endpoint | source |
|---|---|
| `GET /api/v1/analysis/live` | backend memory: latest window, fatigue, alerts of the current recording |
| `GET /api/v1/analysis/sessions` | server, cached 30 s |
| `GET /api/v1/analysis/sessions/{id}/report` | server once, then cached for good (report is final) |
| `GET /api/v1/analysis/sessions/{id}/windows` | server, cached 30 s |
| `GET /api/v1/analysis/insights`, `POST .../insights/{id}/ack` | server, cached 30 s |
| `GET /api/v1/analysis/health` | server, cached 5 min |
| `GET /api/v1/analysis/sessions/{id}/screening` | trained model (this branch); cached for good once the session ended |
| `GET /api/v1/analysis/screening/model` | is the model loaded + its evaluation, cached 5 min |

A recording starts a server session on the first packet and ends it (full report) when the WebSocket closes.
If this server isn't running, the heat map keeps working and the analysis endpoints return 503.
Backend settings: `footify.analysis.*` in `backend/src/main/resources/application.yml` (`FOOTIFY_ANALYSIS_URL`).

Start order: this server (`python run.py`, port 8000), then the backend (`gradlew.bat :backend:bootRun`, port 8080).

## Run it on the demo laptop (Windows)

```powershell
cd server
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run.py
```

It prints the address to put in the app, e.g. `http://192.168.1.20:8000`.
The phone must be on the same network as the laptop. Hackathon Wi-Fi often blocks device-to-device
traffic, so a phone hotspot is the safest choice. The first time, Windows asks whether Python may accept
connections: allow it on **private** networks (or add a firewall rule for TCP port 8000).

### Try it without hardware

With the server running, in a second terminal:

```powershell
.venv\Scripts\python tools\simulator.py demo
```

This creates a team and a player, records 3 baseline runs and then a 5-minute "match" where the player
tires (longer ground contact, weaker push-off, feet rolling inwards, growing imbalance). You'll see live
alerts and then the full report. Other scenarios: `walk`, `run`, `mixed` (standing/walking/running/jumping),
`match --realtime` (real speed, for showing live updates in the app), and `history --sessions 8`
(long-term health trend). Add `--one-side` for a single insole.

### Tests

```powershell
.venv\Scripts\python -m pytest -q
```

## The five analysis modules (`app/ai/`)

On this branch everything is **algorithmic**: biomechanical rules and statistics, no trained models and no
external AI calls (`FOOTIFY_COACH_LLM` defaults to `off`). Trained models are a side project on the
`training_ai` branch.

All of them work on features extracted from 10-second windows (`features.py`): cadence, contact/swing
time, variability, flight and double-support phases, left/right asymmetry, centre of pressure, regional load
split, loading and push-off rates.

| # | module | how it works | needs training data? |
|---|---|---|---|
| 1 | `gait.py`: gait recognition | biomechanical rules (flight phase, cadence, contact time, long flights = jumps) + an optional nearest-centroid model trained from labelled windows | no (training improves it) |
| 2 | `anomaly.py`: anomaly detection | z-scores against the user's personal baseline per activity (auto-built from their first 3 sessions) + absolute limits that work from day one | no |
| 3 | `fatigue.py`: fatigue detection | the first minutes of a session are the fresh reference; drift in 7 fatigue markers gives a 0-100 index, a timeline and first-half vs second-half deltas | no |
| 4 | `coaching.py`: AI coaching | rule-based, prioritised tips for athlete/coach/patient/general. If `ANTHROPIC_API_KEY` is set, Claude rewrites the findings into a short natural message (falls back to the rules on any error) | no |
| 5 | `health.py`: long-term health | trends across sessions + patterns that persist (inward/outward loading, arch contact, asymmetry, stride variability), mapped to associated conditions with a "see a professional" recommendation. Not a diagnosis. | no (≥4 sessions) |

### Optional: Claude coaching

Rule-based coaching is the default and needs nothing. To get naturally phrased messages, authenticate
once (`ant auth login`, or put `ANTHROPIC_API_KEY=...` in `server/.env`) and set `FOOTIFY_COACH_LLM=on`
(`auto` turns it on when `ANTHROPIC_API_KEY` is set). The default model is `claude-opus-5-5`; change it with
`FOOTIFY_COACH_MODEL`.

## Firebase (hybrid storage)

SQLite on the laptop stays the working database: raw frames, windows, baselines, the gait model. The server
**mirrors what the app shows into Firestore**, so the app can read it directly with the Firebase SDK:
`teams`, `users`, `sessions` (with the end-of-session report) and `insights`. See
[docs/DATABASE.md](docs/DATABASE.md#firebase-mirror).

1. Firebase console > Project settings > Service accounts > **Generate new private key**. Save it as
   `server/firebase-key.json` (it is git-ignored, so never commit it).
2. Put `FOOTIFY_FIREBASE_CREDENTIALS=firebase-key.json` in `server/.env` and restart. `GET /api/v1/info` shows
   `"firebase": "enabled"`.
3. Already have data? `POST /api/v1/firebase/resync` copies everything over.

Writes happen in the background and never slow down or break the API. Without credentials the mirror is off.
Create users with their Firebase uid as `id` (`POST /users {"id": uid, ...}`) so both sides share the ids.

## Configuration (`server/.env`, see `.env.example`)

| variable | default | |
|---|---|---|
| `FOOTIFY_PORT` | 8000 | |
| `FOOTIFY_DB` | `data/footify.db` | delete the file to reset all data |
| `FOOTIFY_API_KEY` | unset | require `X-API-Key` on requests |
| `FOOTIFY_WINDOW_S` | 10 | analysis window length |
| `FOOTIFY_BASELINE_SESSIONS` | 3 | sessions used for the automatic baseline |
| `FOOTIFY_COACH_LLM` | off | `off` / `auto` / `on` (optional Claude wording) |
| `FOOTIFY_FIREBASE_CREDENTIALS` | unset | service-account JSON, turns on the Firestore mirror |
| `FOOTIFY_FIREBASE` | auto | `auto` / `on` (application default credentials) / `off` |

## Notes for the firmware

The analysis needs a steady stream: **~50 Hz, every sample sent**. The current `hardware/` code reads once
per second (`READ_INTERVAL_MS = 1000`) and skips unchanged values. That's fine for a heatmap, but too slow to
detect steps, so lower the interval to ~20 ms and send every reading. The app timestamps frames on receipt;
irregular timing is fine because the server resamples.

## Layout

```
server/
  run.py                 start the server (prints LAN address)
  app/
    main.py              FastAPI app, auth, error handling
    routers/core.py      users, teams, devices, sessions, chunks, insights
    routers/ai.py        endpoints for the 5 AI implementations
    routers/live.py      WebSockets
    pipeline.py          chunk -> windows -> live AI -> end-of-session report
    store.py, db.py      SQLite access;  schema.sql  the schema
    firebase_sync.py     mirror to Firestore (hybrid storage)
    ai/                  features + the five AI modules
  clients/               TypeScript + Python clients
  tools/                 synthetic data generator + simulator
  tests/                 end-to-end tests
  docs/                  API.md, DATABASE.md
```

## Trained screening model (`training_ai` branch)

`models/screening.joblib` is a random forest trained on PhysioNet's Parkinson's gait recordings (gaitpdb),
reduced to our layout (heel + forefoot per foot) at 10 Hz. Subject-wise evaluation: balanced accuracy 0.742,
ROC AUC 0.846 (165 subjects). Retrain with `tools/train_screening.py` or `notebooks/training_ai_colab.ipynb`.

* Install: `.venv\Scripts\python -m pip install -r ml\requirements.txt`. **scikit-learn must be 1.6.1**, the
  version the model was saved with (newer versions crash on it). Retraining with another version is fine.
* `GET /api/v1/ai/sessions/{id}/screening` -> probability of a Parkinson's-like walking pattern, per-window
  scores and a disclaimer. Only walking windows are scored and both insoles are needed. Features are rebuilt
  from the raw frames at 10 Hz (the model's rate), not taken from the live 50 Hz pipeline.
* `GET /api/v1/ai/screening/model` -> whether the model loaded, plus its evaluation report.
* The model file is checked before loading: it may only contain scikit-learn/numpy objects.

A screening hint, not a diagnosis.
