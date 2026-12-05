/**
 * Footify server client for the mobile app backend.
 * Dependency-free: uses fetch + WebSocket (React Native / Expo / browser / Node 18+).
 *
 *   const api = new FootifyApi("http://192.168.1.20:8000");
 *   const session = await api.startSession({ userId, activityType: "match", sensorCount: 4 });
 *   const buffer = new ChunkBuffer(api, session.id, { onResult: r => showLive(r) });
 *   // in your BLE notification handler:
 *   buffer.push("L", decodePressurePayload(base64Value));
 *   ...
 *   await buffer.flush();
 *   const report = await api.endSession(session.id, { audience: "athlete" });
 *
 * Full contract: server/docs/API.md
 */

// ------------------------------------------------------------------ types

export type Side = "L" | "R";
export type Role = "athlete" | "patient" | "general";
export type ActivityType = "walk" | "run" | "match" | "training" | "balance" | "free";
export type Audience = "athlete" | "coach" | "patient" | "general";
export type GaitClass = "idle" | "standing" | "walking" | "running" | "sprinting" | "jumping";
export type InsightKind = "gait" | "anomaly" | "fatigue" | "coaching" | "health";
export type Severity = "info" | "warning" | "alert";

export interface Frame { t: number; side: Side; p: number[] }

export interface SensorPos { name: string; x: number; y: number; region: "heel" | "midfoot" | "forefoot" | "toes" }

export interface User {
  id: string; name: string; role: Role; team_id: string | null; birth_year: number | null;
  weight_kg: number | null; height_cm: number | null; shoe_size_eu: number | null;
  dominant_foot: Side | null; created_at: string;
}

export interface Session {
  id: string; user_id: string; activity_type: ActivityType; title: string | null;
  status: "active" | "ended"; started_at: string; ended_at: string | null;
  sample_rate_hz: number; last_seq: number;
  config: { sides: Side[]; sensor_count: Record<Side, number>; layouts: Record<Side, SensorPos[]> };
}

export interface Insight {
  id: string; user_id: string; session_id: string | null; kind: InsightKind; severity: Severity;
  code: string; title: string; message: string; data: any; t_ms: number | null;
  acknowledged: number; created_at: string;
}

export interface WindowResult {
  window_idx: number; t_start_ms: number; t_end_ms: number; activity: GaitClass; activity_conf: number;
  features: {
    cadence_spm: number | null; stance_time_s: number | null; asym_load_pct: number | null;
    cop_x_mean: number | null; cop_x_L?: number | null; cop_x_R?: number | null;
    heel_frac: number | null; forefoot_frac: number | null; flight_ratio: number | null;
    jumps: number | null; coverage?: number | null;
  };
}

export interface ChunkResult {
  session_id: string; seq: number; stored: boolean; duplicate: boolean;
  windows: WindowResult[];
  fatigue: { available: boolean; index: number | null; level?: "low" | "moderate" | "high" } | null;
  insights: Insight[];
}

export interface FatigueResult {
  available: boolean; index: number | null; level?: string; peak_index?: number; activity?: string;
  markers?: { feature: string; label: string; reference: number; current: number; change_pct: number | null; contribution: number }[];
  timeline: { t_ms: number; index: number }[];
  explosiveness_change_pct?: number | null; headline?: string;
}

export interface Coaching {
  audience: Audience; message: string; source: string;
  tips: { title: string; detail: string; priority: number; based_on: string }[];
}

export interface SessionReport {
  session: Partial<Session>; duration_s: number | null;
  gait: { dominant: GaitClass; seconds: Record<string, number>; share: Record<string, number>; jumps_landings: number } | null;
  features: Record<string, number | null> | null;
  fatigue: FatigueResult; anomalies: Insight[]; live_alerts: Insight[]; health: Insight[];
  coaching: Coaching | null; insights: Insight[]; windows: number;
}

export type LiveEvent =
  | { type: "hello"; session_id: string }
  | { type: "chunk_ack"; seq: number; stored: boolean; duplicate: boolean }
  | ({ type: "window"; session_id: string } & WindowResult)
  | { type: "fatigue"; session_id: string; available: boolean; index: number | null; level?: string }
  | { type: "insight"; insight: Insight }
  | { type: "session_ended"; session_id: string; coaching: Coaching | null }
  | { type: "error"; seq?: number; detail: string }
  | { type: "pong" };

// ------------------------------------------------------------------ BLE helpers

/** Decode the insole's BLE characteristic value: little-endian uint16 per sensor. */
export function decodePressurePayload(value: ArrayBuffer | Uint8Array | string): number[] {
  let bytes: Uint8Array;
  if (typeof value === "string") {               // react-native-ble-plx gives base64
    const bin = atob(value);
    bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  } else {
    bytes = value instanceof Uint8Array ? value : new Uint8Array(value);
  }
  const out: number[] = [];
  for (let i = 0; i + 1 < bytes.length; i += 2) out.push(bytes[i] | (bytes[i + 1] << 8));
  return out;
}

// ------------------------------------------------------------------ REST client

export class FootifyError extends Error {
  constructor(public status: number, public detail: string) { super(`${status}: ${detail}`); }
}

export class FootifyApi {
  constructor(public baseUrl: string, private apiKey?: string, private timeoutMs = 30000) {
    this.baseUrl = baseUrl.replace(/\/$/, "");
  }

  private async req<T>(method: string, path: string, body?: unknown, query?: Record<string, any>): Promise<T> {
    const qs = query
      ? "?" + Object.entries(query).filter(([, v]) => v !== undefined && v !== null)
          .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&")
      : "";
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), this.timeoutMs);
    try {
      const res = await fetch(this.baseUrl + path + qs, {
        method,
        headers: { "Content-Type": "application/json", ...(this.apiKey ? { "X-API-Key": this.apiKey } : {}) },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: ctrl.signal,
      });
      const text = await res.text();
      const json = text ? JSON.parse(text) : null;
      if (!res.ok) throw new FootifyError(res.status, json?.detail ? JSON.stringify(json.detail) : text);
      return json as T;
    } finally {
      clearTimeout(timer);
    }
  }

  // meta
  health() { return this.req<{ status: string; version: string }>("GET", "/health"); }
  info() { return this.req<any>("GET", "/api/v1/info"); }

  // teams & users
  createTeam(name: string, sport?: string) { return this.req<any>("POST", "/api/v1/teams", { name, sport }); }
  teamOverview(teamId: string) { return this.req<any>("GET", `/api/v1/teams/${teamId}/overview`); }
  createUser(user: Partial<User> & { name: string }) { return this.req<User>("POST", "/api/v1/users", user); }
  getUser(userId: string) { return this.req<User & { devices: any[]; baselines: any[] }>("GET", `/api/v1/users/${userId}`); }
  updateUser(userId: string, patch: Partial<User>) { return this.req<User>("PATCH", `/api/v1/users/${userId}`, patch); }
  registerDevice(userId: string, side: Side, d: { sensor_count: number; hardware_id?: string; firmware?: string;
    layout?: SensorPos[]; calibration?: { offset: number[]; gain: number[] } }) {
    return this.req<any>("PUT", `/api/v1/users/${userId}/devices/${side}`, d);
  }

  // sessions
  startSession(o: { userId: string; activityType?: ActivityType; title?: string; sides?: Side[];
    sensorCount?: number; sampleRateHz?: number; layout?: SensorPos[]; notes?: string }) {
    return this.req<Session>("POST", "/api/v1/sessions", {
      user_id: o.userId, activity_type: o.activityType ?? "free", title: o.title, sides: o.sides ?? ["L", "R"],
      sensor_count: o.sensorCount, sample_rate_hz: o.sampleRateHz ?? 50, layout: o.layout, notes: o.notes,
    });
  }
  uploadChunk(sessionId: string, seq: number, frames: Frame[]) {
    return this.req<ChunkResult>("POST", `/api/v1/sessions/${sessionId}/chunks`, { seq, frames });
  }
  endSession(sessionId: string, o: { audience?: Audience; useLlm?: boolean } = {}) {
    return this.req<SessionReport>("POST", `/api/v1/sessions/${sessionId}/end`, { audience: o.audience, use_llm: o.useLlm });
  }
  getSession(sessionId: string) { return this.req<Session>("GET", `/api/v1/sessions/${sessionId}`); }
  listSessions(userId: string, limit = 50) { return this.req<any[]>("GET", "/api/v1/sessions", undefined, { user_id: userId, limit }); }
  report(sessionId: string) { return this.req<SessionReport>("GET", `/api/v1/sessions/${sessionId}/report`); }
  windows(sessionId: string, fromIdx = 0) { return this.req<any[]>("GET", `/api/v1/sessions/${sessionId}/windows`, undefined, { from_idx: fromIdx }); }
  raw(sessionId: string, fromMs = 0, toMs?: number) {
    return this.req<Partial<Record<Side, { t: number[]; p: number[][] }>>>("GET", `/api/v1/sessions/${sessionId}/raw`, undefined, { from_ms: fromMs, to_ms: toMs });
  }
  deleteSession(sessionId: string) { return this.req<any>("DELETE", `/api/v1/sessions/${sessionId}`); }

  // insights
  insights(userId: string, o: { kind?: InsightKind; unacknowledged?: boolean; limit?: number } = {}) {
    return this.req<Insight[]>("GET", `/api/v1/users/${userId}/insights`, undefined, o);
  }
  ackInsight(insightId: string) { return this.req<any>("POST", `/api/v1/insights/${insightId}/ack`); }

  // AI 1 - gait recognition
  gait(sessionId: string) { return this.req<any>("GET", `/api/v1/ai/sessions/${sessionId}/gait`); }
  classifyFrames(sensorCount: number, frames: Frame[], layout?: SensorPos[]) {
    return this.req<any[]>("POST", "/api/v1/ai/gait/classify", { sensor_count: sensorCount, frames, layout });
  }
  labelGait(sessionId: string, tStartMs: number, tEndMs: number, label: GaitClass) {
    return this.req<any>("POST", "/api/v1/ai/gait/labels", { session_id: sessionId, t_start_ms: tStartMs, t_end_ms: tEndMs, label });
  }
  trainGait() { return this.req<any>("POST", "/api/v1/ai/gait/train"); }

  // AI 2 - anomaly detection
  anomalies(sessionId: string) { return this.req<any>("GET", `/api/v1/ai/sessions/${sessionId}/anomalies`); }
  baselines(userId: string) { return this.req<any[]>("GET", `/api/v1/ai/users/${userId}/baseline`); }
  setBaseline(userId: string, activity: GaitClass, o: { sessionIds?: string[]; lastN?: number } = {}) {
    return this.req<any>("POST", `/api/v1/ai/users/${userId}/baseline`, { activity, session_ids: o.sessionIds, last_n: o.lastN });
  }

  // AI 3 - fatigue
  fatigue(sessionId: string) { return this.req<FatigueResult>("GET", `/api/v1/ai/sessions/${sessionId}/fatigue`); }

  // AI 4 - coaching
  coaching(sessionId: string, audience: Audience = "athlete", o: { useLlm?: boolean; save?: boolean } = {}) {
    return this.req<Coaching>("GET", `/api/v1/ai/sessions/${sessionId}/coaching`, undefined,
      { audience, use_llm: o.useLlm, save: o.save });
  }

  // AI 5 - long-term health
  userHealth(userId: string, activity?: GaitClass) { return this.req<any>("GET", `/api/v1/ai/users/${userId}/health`, undefined, { activity }); }

  // live
  liveSession(sessionId: string, onEvent: (e: LiveEvent) => void): LiveSocket {
    return new LiveSocket(this.wsUrl(`/ws/sessions/${sessionId}`), onEvent);
  }
  liveUser(userId: string, onEvent: (e: LiveEvent) => void): LiveSocket {
    return new LiveSocket(this.wsUrl(`/ws/users/${userId}`), onEvent);
  }
  private wsUrl(path: string) {
    const url = this.baseUrl.replace(/^http/, "ws") + path;
    return this.apiKey ? `${url}?api_key=${encodeURIComponent(this.apiKey)}` : url;
  }
}

// ------------------------------------------------------------------ live socket (auto-reconnect)

export class LiveSocket {
  private ws?: WebSocket;
  private closed = false;
  private retry = 0;
  private ping?: ReturnType<typeof setInterval>;

  constructor(private url: string, private onEvent: (e: LiveEvent) => void) { this.open(); }

  private open() {
    this.ws = new WebSocket(this.url);
    this.ws.onopen = () => {
      this.retry = 0;
      this.ping = setInterval(() => this.send({ type: "ping" }), 20000);
    };
    this.ws.onmessage = (m) => { try { this.onEvent(JSON.parse(String(m.data))); } catch { /* ignore */ } };
    this.ws.onclose = () => {
      if (this.ping) clearInterval(this.ping);
      if (!this.closed) setTimeout(() => this.open(), Math.min(10000, 500 * 2 ** this.retry++));
    };
  }

  /** Optional: stream chunks over the socket instead of REST ({type:"chunk", seq, frames}). */
  send(msg: object) { if (this.ws?.readyState === 1) this.ws.send(JSON.stringify(msg)); }
  close() { this.closed = true; this.ws?.close(); }
}

// ------------------------------------------------------------------ chunk buffer (the "hoarding")

/**
 * Collects BLE frames in memory, shows nothing itself, and uploads a chunk to the server
 * every `chunkMs` of data. Failed uploads are kept and retried in order (seq is idempotent
 * on the server, so a retry after a timeout can never duplicate data).
 */
export class ChunkBuffer {
  private frames: Frame[] = [];
  private pending: { seq: number; frames: Frame[] }[] = [];
  private seq = 0;
  private t0: number | null = null;
  private sending = false;

  constructor(
    private api: FootifyApi,
    private sessionId: string,
    private opts: { chunkMs?: number; onResult?: (r: ChunkResult) => void; onError?: (e: unknown) => void;
                    now?: () => number } = {},
  ) {}

  /** Call from the BLE notification handler. `t` defaults to ms since the first frame. */
  push(side: Side, pressures: number[], t?: number) {
    const now = this.opts.now ? this.opts.now() : Date.now();
    if (this.t0 === null) this.t0 = now;
    this.frames.push({ t: t ?? now - this.t0, side, p: pressures });
    const chunkMs = this.opts.chunkMs ?? 2000;
    if (this.frames.length > 1 && this.frames[this.frames.length - 1].t - this.frames[0].t >= chunkMs) {
      this.pending.push({ seq: this.seq++, frames: this.frames });
      this.frames = [];
      void this.drain();
    }
  }

  /** Latest frames not yet uploaded (e.g. to draw the live heatmap). */
  get current(): readonly Frame[] { return this.frames; }

  /** Upload everything left (call before endSession). */
  async flush() {
    if (this.frames.length) {
      this.pending.push({ seq: this.seq++, frames: this.frames });
      this.frames = [];
    }
    await this.drain();
    if (this.pending.length) throw new Error(`${this.pending.length} chunk(s) could not be uploaded`);
  }

  private async drain() {
    if (this.sending) return;
    this.sending = true;
    try {
      while (this.pending.length) {
        const next = this.pending[0];
        try {
          const r = await this.api.uploadChunk(this.sessionId, next.seq, next.frames);
          this.pending.shift();
          this.opts.onResult?.(r);
        } catch (e) {
          this.opts.onError?.(e);
          if (e instanceof FootifyError && e.status >= 400 && e.status < 500) { this.pending.shift(); continue; }
          break; // network problem: keep it, retry on the next push/flush
        }
      }
    } finally {
      this.sending = false;
    }
  }
}
