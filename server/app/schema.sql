-- Footify database schema (SQLite).
-- Full description of every table and JSON blob: docs/DATABASE.md
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS teams (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    sport       TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'general',   -- athlete | patient | general
    team_id       TEXT REFERENCES teams(id) ON DELETE SET NULL,
    birth_year    INTEGER,
    weight_kg     REAL,
    height_cm     REAL,
    shoe_size_eu  REAL,
    dominant_foot TEXT,                             -- L | R
    created_at    TEXT NOT NULL
);

-- One row per insole (left / right) a user owns.
CREATE TABLE IF NOT EXISTS devices (
    user_id          TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    side             TEXT NOT NULL CHECK (side IN ('L', 'R')),
    hardware_id      TEXT,                         -- BLE MAC / name
    firmware         TEXT,
    sensor_count     INTEGER NOT NULL,
    layout_json      TEXT NOT NULL,                -- [{name,x,y,region}, ...]
    calibration_json TEXT,                         -- {"offset":[...], "gain":[...]}
    updated_at       TEXT NOT NULL,
    PRIMARY KEY (user_id, side)
);

-- A workout / recording. Created by the app before streaming starts.
CREATE TABLE IF NOT EXISTS sessions (
    id                 TEXT PRIMARY KEY,           -- uuid4 hex, the "workout id"
    user_id            TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    activity_type      TEXT NOT NULL DEFAULT 'free',  -- walk | run | match | training | balance | free
    title              TEXT,
    status             TEXT NOT NULL DEFAULT 'active', -- active | ended
    started_at         TEXT NOT NULL,
    ended_at           TEXT,
    sample_rate_hz     REAL NOT NULL DEFAULT 50,
    config_json        TEXT NOT NULL,              -- layout + calibration snapshot per side
    processed_until_ms INTEGER NOT NULL DEFAULT 0, -- end of last analysed window
    last_seq           INTEGER NOT NULL DEFAULT -1,
    notes              TEXT,
    created_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, started_at);

-- Raw readings, exactly as the app uploaded them, one row per chunk.
CREATE TABLE IF NOT EXISTS raw_chunks (
    session_id   TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    seq          INTEGER NOT NULL,
    t_start_ms   INTEGER NOT NULL,
    t_end_ms     INTEGER NOT NULL,
    n_frames     INTEGER NOT NULL,
    frames_json  TEXT NOT NULL,                    -- {"L":{"t":[...],"p":[[...]]},"R":{...}}
    received_at  TEXT NOT NULL,
    PRIMARY KEY (session_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_chunks_time ON raw_chunks(session_id, t_end_ms);

-- Extracted features per analysis window (default 10 s).
CREATE TABLE IF NOT EXISTS window_features (
    session_id     TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    window_idx     INTEGER NOT NULL,
    t_start_ms     INTEGER NOT NULL,
    t_end_ms       INTEGER NOT NULL,
    activity       TEXT NOT NULL,                  -- gait recognition label
    activity_conf  REAL NOT NULL,
    features_json  TEXT NOT NULL,
    PRIMARY KEY (session_id, window_idx)
);

-- One aggregated feature vector per finished session (input for baselines + long-term health).
CREATE TABLE IF NOT EXISTS session_summaries (
    session_id    TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
    user_id       TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    activity      TEXT NOT NULL,                   -- dominant gait class of the session
    started_at    TEXT NOT NULL,
    duration_s    REAL NOT NULL,
    features_json TEXT NOT NULL,                   -- mean of window features for the dominant activity
    gait_json     TEXT NOT NULL,                   -- seconds spent in each gait class
    fatigue_json  TEXT,
    computed_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_summaries_user ON session_summaries(user_id, activity, started_at);

-- Personal baseline per user and activity: {feature: {mean, std, n}}.
CREATE TABLE IF NOT EXISTS baselines (
    user_id          TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    activity         TEXT NOT NULL,
    features_json    TEXT NOT NULL,
    session_ids_json TEXT NOT NULL,
    n_sessions       INTEGER NOT NULL,
    locked           INTEGER NOT NULL DEFAULT 0,   -- 1 = set explicitly, don't auto-update
    updated_at       TEXT NOT NULL,
    PRIMARY KEY (user_id, activity)
);

-- Every AI output that is shown to a user.
CREATE TABLE IF NOT EXISTS insights (
    id           TEXT PRIMARY KEY,
    user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_id   TEXT REFERENCES sessions(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL,                    -- gait | anomaly | fatigue | coaching | health
    severity     TEXT NOT NULL DEFAULT 'info',     -- info | warning | alert
    code         TEXT NOT NULL,                    -- machine readable, e.g. ASYMMETRY_HIGH
    title        TEXT NOT NULL,
    message      TEXT NOT NULL,
    data_json    TEXT,
    t_ms         INTEGER,                          -- position inside the session, if any
    acknowledged INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_insights_user ON insights(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_insights_session ON insights(session_id, kind);

-- Labelled windows used to train the gait classifier.
CREATE TABLE IF NOT EXISTS gait_labels (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       TEXT REFERENCES users(id) ON DELETE CASCADE,
    session_id    TEXT REFERENCES sessions(id) ON DELETE SET NULL,
    label         TEXT NOT NULL,
    features_json TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

-- Small key/value store (trained gait model, etc.).
CREATE TABLE IF NOT EXISTS kv (
    key        TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
