# Footify database

SQLite, one file (`server/data/footify.db`, override with `FOOTIFY_DB`). It is created on first start
from [`app/schema.sql`](../app/schema.sql). Only the server touches it; the app never talks to the DB directly.

Why SQLite: zero setup on the demo laptop, survives restarts, a single file you can copy or delete
to reset. The schema is plain SQL, so moving to Postgres later is just a matter of swapping the connection in
`app/db.py` (JSON columns become `jsonb`).

All ids are `uuid4` hex strings (users may also bring their own id, e.g. a Firebase uid).
All timestamps are ISO-8601 UTC strings. Columns ending in `_json` hold JSON text; the API returns them decoded
without the suffix (`features_json` -> `features`).

## Entity overview

```
teams 1---* users 1---* devices        (one per side: L / R)
              |
              1---* sessions 1---* raw_chunks          raw readings, exactly as uploaded
              |           1---* window_features     features + gait class per 10 s window
              |           1---1 session_summaries   one feature vector per finished session
              |           1---* insights            every AI output (also user-level ones)
              1---* baselines                        personal reference per activity
gait_labels (training data)       kv (trained gait model, misc)
```

## Data flow

1. App creates a **session** (`POST /sessions`) -> gets `session.id` (the workout id).
2. App uploads **raw_chunks** (`POST /sessions/{id}/chunks`, `seq` = 0,1,2...).
3. On every chunk the server cuts complete 10 s windows -> **window_features** (+ gait class), runs live
   anomaly/fatigue checks -> **insights** with `t_ms` set.
4. `POST /sessions/{id}/end` -> **session_summaries**, session-level **insights** (`t_ms` NULL), **baselines**
   update, long-term health check, coaching.

## Tables

### `teams`
| column | type | notes |
|---|---|---|
| id | TEXT PK | |
| name | TEXT | |
| sport | TEXT | optional |
| created_at | TEXT | |

### `users`
| column | type | notes |
|---|---|---|
| id | TEXT PK | generated or client-supplied |
| name | TEXT | |
| role | TEXT | `athlete` \| `patient` \| `general` - picks the default coaching audience |
| team_id | TEXT FK teams | nullable |
| birth_year, weight_kg, height_cm, shoe_size_eu | | optional profile |
| dominant_foot | TEXT | `L` \| `R` |
| created_at | TEXT | |

### `devices`
One insole. PK (`user_id`, `side`). New sessions **snapshot** this config, so changing it later never breaks
old recordings.

| column | type | notes |
|---|---|---|
| side | TEXT | `L` \| `R` |
| hardware_id, firmware | TEXT | BLE name / MAC, firmware version |
| sensor_count | INTEGER | number of pressure values per frame |
| layout_json | TEXT | `[{"name","x","y","region"}]` - see *Sensor coordinates* |
| calibration_json | TEXT | `{"offset":[...], "gain":[...]}` per sensor, nullable |
| updated_at | TEXT | |

### `sessions`
| column | type | notes |
|---|---|---|
| id | TEXT PK | the workout id |
| user_id | TEXT FK | |
| activity_type | TEXT | what the user said: `walk` `run` `match` `training` `balance` `free` |
| title, notes | TEXT | |
| status | TEXT | `active` -> `ended` |
| started_at, ended_at | TEXT | |
| sample_rate_hz | REAL | nominal rate (frames may be irregular, server resamples) |
| config_json | TEXT | `{"sides":["L","R"], "sensor_count":{"L":4,"R":4}, "layouts":{...}, "calibration":{...}}` |
| processed_until_ms | INTEGER | end of the last analysed window (internal cursor) |
| last_seq | INTEGER | highest chunk seq received (-1 = none) - the app can resume from here |

### `raw_chunks`
PK (`session_id`, `seq`) -> uploading the same seq twice is a no-op (safe retries).

| column | type | notes |
|---|---|---|
| seq | INTEGER | 0,1,2... |
| t_start_ms, t_end_ms | INTEGER | min/max frame time in the chunk (ms since session start) |
| n_frames | INTEGER | |
| frames_json | TEXT | columnar: `{"L":{"t":[0,20,...],"p":[[812,30,1200,400],...]},"R":{...}}` |
| received_at | TEXT | |

Raw values are stored **uncalibrated**, exactly as the insole sent them, so calibration can be redone later.

### `window_features`
PK (`session_id`, `window_idx`). One row per analysis window (`FOOTIFY_WINDOW_S`, default 10 s).

| column | type | notes |
|---|---|---|
| t_start_ms, t_end_ms | INTEGER | |
| activity | TEXT | gait class: `idle` `standing` `walking` `running` `sprinting` `jumping` |
| activity_conf | REAL | 0..1 |
| features_json | TEXT | see *Feature dictionary* |

### `session_summaries`
One row per ended session. Input for baselines and long-term health.

| column | type | notes |
|---|---|---|
| session_id | TEXT PK | |
| user_id | TEXT | denormalised for fast per-user queries |
| activity | TEXT | dominant gait class of the session |
| started_at | TEXT | copied from session, used for time ordering |
| duration_s | REAL | |
| features_json | TEXT | mean of the window features of the dominant activity |
| gait_json | TEXT | `{"dominant","seconds":{class:s},"share":{class:0..1},"jumps_landings"}` |
| fatigue_json | TEXT | full fatigue analysis (index, markers, timeline, halves) |
| computed_at | TEXT | |

### `baselines`
PK (`user_id`, `activity`). `features_json` = `{feature: {"mean", "std", "n"}}`.
Built automatically from the user's first `FOOTIFY_BASELINE_SESSIONS` (3) sessions of an activity;
`POST /ai/users/{id}/baseline` rebuilds it from chosen sessions and sets `locked = 1` (no more auto updates).

### `insights`
Every AI output the user can see.

| column | type | notes |
|---|---|---|
| id | TEXT PK | |
| user_id | TEXT | |
| session_id | TEXT | nullable |
| kind | TEXT | `gait` `anomaly` `fatigue` `coaching` `health` |
| severity | TEXT | `info` `warning` `alert` |
| code | TEXT | machine-readable, e.g. `ASYMMETRY_HIGH`, `FATIGUE_HIGH`, `DEVIATION_CADENCE_SPM`, `PERSISTENT_MEDIAL_LOADING` |
| title, message | TEXT | ready to show |
| data_json | TEXT | the full structured result behind the message |
| t_ms | INTEGER | set = live alert raised at that point of the session; NULL = end-of-session / long-term |
| acknowledged | INTEGER | 0/1, set by `POST /insights/{id}/ack` |
| created_at | TEXT | |

### `gait_labels`
Training examples for the gait model: `label` + the `features_json` of a window. Filled by
`POST /ai/gait/labels`, consumed by `POST /ai/gait/train`.

### `kv`
`key` -> `value_json`. Currently `gait_model` (the trained nearest-centroid model).

## Sensor coordinates

Same frame for both feet, so left and right are directly comparable:

* `x` in [-1, 1]: **-1 = lateral edge** (little-toe side), **+1 = medial edge** (big-toe side / arch)
* `y` in [0, 1]: **0 = back of the heel**, 1 = tip of the toes
* `region`: `heel` | `midfoot` | `forefoot` | `toes`

Defaults exist for 1, 2, 3, 4, 6 and 8 sensors (`GET /api/v1/info`). With the current 2-sensor prototype the
default is heel + forefoot; medial/lateral features need sensors at different `x`.

## Feature dictionary (`features_json`)

| feature | meaning |
|---|---|
| `cadence_spm` | steps per minute (both feet; doubled if only one insole) |
| `stance_time_s` / `swing_time_s` | mean ground contact / swing time per step |
| `stance_cv`, `stride_cv` | variability (std/mean) of contact and stride time |
| `contact_ratio`, `contact_ratio_L/R` | share of time the foot is loaded |
| `flight_ratio` | share of time both feet are off the ground (running / jumping) |
| `double_support_ratio` | share of time both feet are loaded (walking / standing) |
| `jumps`, `max_flight_s` | flight phases > 250 ms (jump + landing), longest flight |
| `asym_load_pct`, `asym_stance_pct`, `asym_peak_pct` | left/right symmetry index in %, **+ = left side larger** |
| `cop_x_mean`, `cop_x_L`, `cop_x_R` | mean centre of pressure across the foot, **+ = medial (inside)** |
| `cop_y_mean` | mean centre of pressure along the foot (0 heel - 1 toes) |
| `cop_sway` | CoP path velocity (balance; only meaningful when standing) |
| `heel_frac`, `midfoot_frac`, `forefoot_frac`, `toes_frac` | share of total load per region |
| `loading_rate` | impact steepness at foot strike, normalised (1/s) |
| `push_off_rate` | unloading steepness at toe-off - explosiveness proxy (1/s) |
| `peak_norm` | mean step peak relative to the window reference load |
| `load_L`, `load_R` | mean total load per foot (calibrated units) |
| `coverage` | 0..1 share of the window backed by real samples (BLE drop-outs lower it) |
| `steps`, `duration_s`, `sides` | bookkeeping |
| `gait_reason`, `gait_source` | why the gait class was chosen (`rules`, `model`, `rules+model`) |

## Firebase mirror

Hybrid storage: SQLite is the source of truth and holds the heavy time-series data. The server copies the
display data to Firestore (`app/firebase_sync.py`) whenever it changes, so the app can read and listen with the
Firebase SDK instead of polling the server. The app should **only read** these collections; writes go through
the server API.

| collection | doc id | written when | fields |
|---|---|---|---|
| `teams` | team id | team created | same as the `teams` table |
| `users` | user id (use the Firebase uid) | user created / patched | same as the `users` table |
| `sessions` | session id | created; again at `/end`; deleted with the session | `user_id, activity_type, title, notes, status, started_at, ended_at, sample_rate_hz, sides`; after `/end` also `duration_s, windows, detected_activity, gait, features, fatigue, fatigue_index, coaching, insight_ids` |
| `insights` | insight id | every insight (live alerts arrive within ~1 s); `acknowledged` updated on ack | same as the `insights` table (`data` decoded) |

Not mirrored: `raw_chunks`, `window_features`, `baselines`, `gait_labels`, `kv`. Use the server API for raw replay,
per-window charts and the AI endpoints.

Firestore cannot store arrays inside arrays, so any such value is stored as a JSON string. NaN becomes `null`.

Typical app queries (add the composite indexes Firestore suggests the first time):

```ts
query(collection(db, "sessions"), where("user_id", "==", uid), orderBy("started_at", "desc"))
query(collection(db, "insights"), where("user_id", "==", uid), where("acknowledged", "==", false))
query(collection(db, "insights"), where("session_id", "==", sessionId))   // live alerts during a workout
```

Suggested security rules: users read their own docs; the server writes with the admin SDK, which bypasses rules.

```
match /users/{uid}     { allow read: if request.auth.uid == uid; }
match /sessions/{id}   { allow read: if request.auth.uid == resource.data.user_id; }
match /insights/{id}   { allow read: if request.auth.uid == resource.data.user_id; }
match /teams/{id}      { allow read: if request.auth != null; }
```
