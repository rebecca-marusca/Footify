# Footify server API - contract for the app backend

Base URL: `http://<laptop-ip>:8000` (printed by `python run.py`). Interactive docs with every schema:
`/docs`. Ready-made clients: [`clients/footifyApi.ts`](../clients/footifyApi.ts) (React Native / web) and
[`clients/footify_client.py`](../clients/footify_client.py).

* JSON everywhere. Errors: `{"detail": "..."}` with 400 (bad input), 404 (unknown id), 401 (bad key), 422 (schema).
* Auth: none by default. If the server sets `FOOTIFY_API_KEY`, send `X-API-Key: <key>` (WebSocket: `?api_key=`).
* Time inside a session is always **`t` = milliseconds since the session started**, measured by the app.

## How the app talks to the server

```
 insole --BLE notify (uint16 LE per sensor, ~50 Hz)--> app
 app:   decode -> draw live heatmap/CoP locally -> push frame into ChunkBuffer
        every 2 s of data: POST /sessions/{id}/chunks {seq, frames}  (retry same seq on failure)
        <- response: new 10 s windows (gait class, cadence, asymmetry...), fatigue index, new alerts
        optional: WebSocket /ws/sessions/{id} to receive the same events on other devices (coach tablet)
 end:   POST /sessions/{id}/end -> full report (gait, anomalies, fatigue, coaching, health)
 later: GET reports / insights / AI endpoints for history screens
```

## 1. Setup

### `POST /api/v1/users` -> 201 `User`
```json
{"name": "Johnny", "role": "athlete", "team_id": null, "weight_kg": 72, "dominant_foot": "R"}
```
`role`: `athlete` | `patient` | `general`. Optional `id` lets you reuse an existing id (e.g. Firebase uid).
Also: `GET /users`, `GET /users/{id}` (with `devices`, `baselines`), `PATCH /users/{id}`.

### `PUT /api/v1/users/{id}/devices/{L|R}` (optional but recommended)
```json
{"sensor_count": 4, "hardware_id": "ESP32C6_Pressure", "firmware": "0.1",
 "layout": [{"name":"heel","x":0,"y":0.1,"region":"heel"}, ...],
 "calibration": {"offset": [40,35,38,41], "gain": [1,1,1.1,1]}}
```
`layout` and `calibration` are optional (defaults per sensor count, no calibration).
Coordinates: x -1 lateral ... +1 medial, y 0 heel ... 1 toes. See [DATABASE.md](DATABASE.md#sensor-coordinates).

### Teams (coach view)
`POST /api/v1/teams {"name","sport"}`, `GET /teams/{id}` (with members),
`GET /teams/{id}/overview` -> every player's last session (+ `fatigue_index`) and open warnings/alerts.

## 2. Recording a session

### `POST /api/v1/sessions` -> 201 `Session`
```json
{"user_id": "...", "activity_type": "match", "title": "Sunday game",
 "sides": ["L", "R"], "sensor_count": 4, "sample_rate_hz": 50}
```
`sensor_count` is only needed when no device is registered. Keep `session.id` - it is the workout id.

### `POST /api/v1/sessions/{id}/chunks` -> `ChunkResult`
```json
{"seq": 0,
 "frames": [{"t": 0,  "side": "L", "p": [812, 30, 1200, 400]},
            {"t": 3,  "side": "R", "p": [790, 25, 1100, 380]},
            {"t": 20, "side": "L", "p": [820, 33, 1190, 410]}]}
```
* `seq` starts at 0 and increases by 1 per chunk. Re-sending a seq returns `"duplicate": true` and changes nothing,
  so **always retry with the same seq** after a timeout.
* Frames can be in any order, L and R interleaved, irregular timing - the server sorts and resamples.
* `p` must have exactly `sensor_count` values (raw ADC, no calibration needed).
* Recommended: 2 s of data per chunk (~200 frames for 2 insoles at 50 Hz).

Response:
```json
{"session_id": "...", "seq": 5, "stored": true, "duplicate": false, "frames": 200,
 "t_start_ms": 10000, "t_end_ms": 11980,
 "windows": [{"window_idx": 0, "t_start_ms": 0, "t_end_ms": 10000, "activity": "running",
              "activity_conf": 0.8,
              "features": {"cadence_spm": 168, "stance_time_s": 0.23, "asym_load_pct": 1.2,
                           "cop_x_mean": -0.06, "cop_x_L": -0.05, "cop_x_R": -0.07, "heel_frac": 0.31,
                           "forefoot_frac": 0.55, "flight_ratio": 0.35, "jumps": 0, "coverage": 1.0}}],
 "fatigue": {"available": true, "index": 41.5, "level": "moderate"},
 "insights": [{"id": "...", "kind": "fatigue", "severity": "warning", "code": "FATIGUE_MODERATE",
               "title": "Fatigue is building", "message": "Fatigue index 41/100: ...", "t_ms": 180000, ...}]}
```
`windows` is empty until 10 s of new data have arrived. `insights` are live alerts - show them as notifications.

### `POST /api/v1/sessions/{id}/end` -> `SessionReport`
Body (optional): `{"audience": "athlete" | "coach" | "patient" | "general", "use_llm": true}`.
Processes the leftover data, runs all five AI modules and returns the report below. Takes < 1 s
(+ a few seconds when LLM coaching is on).

### `GET /api/v1/sessions/{id}/report` -> `SessionReport`
```json
{"session": {...}, "duration_s": 300.0, "windows": 30,
 "gait":     {"dominant": "running", "seconds": {"running": 280, "sprinting": 20},
              "share": {"running": 0.93, "sprinting": 0.07}, "jumps_landings": 0},
 "features": {"cadence_spm": 161.2, "asym_load_pct": 4.1, "...": "session averages, see DATABASE.md"},
 "fatigue":  {"available": true, "index": 60.0, "level": "high", "peak_index": 64.1,
              "markers": [{"feature": "stance_time_s", "label": "ground contact time", "reference": 0.23,
                           "current": 0.28, "change_pct": 20.1, "contribution": 1.0}, ...],
              "timeline": [{"t_ms": 60000, "index": 3.2}, ...],
              "halves": {"push_off_rate": {"first": 15.1, "second": 13.8, "change_pct": -8.6}, ...},
              "explosiveness_change_pct": -8.6},
 "anomalies":   [Insight, ...],   // end-of-session findings vs baseline (incl. "Late in the session: ...")
 "live_alerts": [Insight, ...],   // alerts raised while recording, ordered by t_ms
 "health":      [Insight, ...],   // long-term findings triggered by this session
 "coaching":    {"audience": "athlete", "message": "...", "source": "rules" | "llm:<model>",
                 "tips": [{"title": "...", "detail": "...", "priority": 1, "based_on": "fatigue"}]},
 "insights":    [Insight, ...]}   // everything above in one list
```

### Other session endpoints
| method | path | returns |
|---|---|---|
| GET | `/api/v1/sessions?user_id=&limit=` | history list (incl. `detected_activity`, `duration_s`, `fatigue_index`) |
| GET | `/api/v1/sessions/{id}` | session incl. `last_seq` (resume uploads from `last_seq + 1`) |
| GET | `/api/v1/sessions/{id}/windows?from_idx=` | all windows with full features (charts) |
| GET | `/api/v1/sessions/{id}/raw?from_ms=&to_ms=` | raw frames, columnar `{"L":{"t":[],"p":[[]]}}`, `to_ms` inclusive (replay heatmap) |
| DELETE | `/api/v1/sessions/{id}` | deletes session and everything derived from it |

## 3. AI endpoints (what the backend calls)

| # | AI | endpoint | use |
|---|---|---|---|
| 1 | Gait recognition | `GET /api/v1/ai/sessions/{id}/gait` | `summary` + `timeline` of classes per window |
| 1 | | `POST /api/v1/ai/gait/classify` `{sensor_count, frames, layout?}` | stateless classification of any buffer, nothing stored |
| 1 | | `POST /api/v1/ai/gait/labels` `{session_id, t_start_ms, t_end_ms, label}` | mark a recorded range as training data |
| 1 | | `POST /api/v1/ai/gait/train`, `GET/DELETE /api/v1/ai/gait/model` | fit / inspect / reset the learned model |
| 2 | Anomaly detection | `GET /api/v1/ai/sessions/{id}/anomalies` | `findings` vs baseline + codes per window (works live) |
| 2 | | `GET /api/v1/ai/users/{id}/baseline` | baselines per activity |
| 2 | | `POST /api/v1/ai/users/{id}/baseline` `{activity, session_ids? , last_n?}` | rebuild + lock a baseline ("this was a good day") |
| 3 | Fatigue detection | `GET /api/v1/ai/sessions/{id}/fatigue` | index 0-100, level, markers, timeline, halves, `headline` (works live) |
| 4 | AI coaching | `GET /api/v1/ai/sessions/{id}/coaching?audience=&use_llm=&save=` | message + prioritised tips (works live) |
| 5 | Long-term health | `GET /api/v1/ai/users/{id}/health?activity=` | trends per feature + persistent-pattern findings + disclaimer |

### Insights
`GET /api/v1/users/{id}/insights?kind=&unacknowledged=true&limit=` - the user's feed.
`POST /api/v1/insights/{id}/ack` - mark as seen.

`Insight`: `{id, user_id, session_id, kind, severity, code, title, message, data, t_ms, acknowledged, created_at}`

Codes you can switch on in the UI:

| kind | codes |
|---|---|
| gait | `GAIT_SUMMARY` |
| anomaly | `ASYMMETRY`, `ASYMMETRY_HIGH`, `CONTACT_ASYMMETRY`, `MEDIOLATERAL_SHIFT`, `IRREGULAR_STEPS`, `DEVIATION_<FEATURE>` |
| fatigue | `FATIGUE_MODERATE`, `FATIGUE_HIGH` (live), `FATIGUE_SESSION` (end) |
| coaching | `COACHING_SESSION`, `COACHING_ON_DEMAND` |
| health | `PROGRESSIVE_<FEATURE>`, `PERSISTENT_MEDIAL_LOADING`, `PERSISTENT_LATERAL_LOADING`, `HIGH_ARCH_CONTACT`, `LOW_ARCH_CONTACT`, `PERSISTENT_ASYMMETRY`, `GAIT_VARIABILITY` |

## 4. WebSockets (live)

### `ws://<host>:8000/ws/sessions/{id}`
Server -> client events:
```json
{"type": "hello", "session_id": "..."}
{"type": "window", "session_id": "...", "window_idx": 3, "activity": "running", "features": {...}, ...}
{"type": "fatigue", "session_id": "...", "available": true, "index": 41.5, "level": "moderate"}
{"type": "insight", "insight": {...}}
{"type": "session_ended", "session_id": "...", "coaching": {...}}
{"type": "chunk_ack", "seq": 4, "stored": true, "duplicate": false}
{"type": "error", "seq": 4, "detail": "..."}
{"type": "pong"}
```
Client -> server: `{"type": "ping"}`, or stream data instead of REST:
`{"type": "chunk", "seq": 4, "frames": [...]}` (same rules as the REST chunk upload).
Events are broadcast to everyone connected to that session (athlete's phone + coach's tablet).

### `ws://<host>:8000/ws/users/{id}`
Receives every `insight` event for that user (notifications, coach dashboard).

## 5. Meta
`GET /health` -> `{"status":"ok"}`, `GET /api/v1/info` -> window length, default layouts,
whether LLM coaching is enabled, whether an API key is required, Firebase mirror status.
`POST /api/v1/firebase/resync` -> copies all existing data to Firestore, returns counts.

## 6. Firebase
Users, sessions (with reports) and insights are also mirrored to Firestore, so the app can read them with the
Firebase SDK, including live alerts via `onSnapshot`. Layout: [DATABASE.md](DATABASE.md#firebase-mirror).
