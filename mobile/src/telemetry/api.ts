import { getApiBaseUrl, getTelemetryWebSocketUrl, getTimeZone } from './config.ts';
import type { AnalysisLive, AnalysisReport, AnalysisSession, HeatMap, Period, Statistics, TelemetrySource } from './types.ts';

export type ConnectionState = 'connecting' | 'connected' | 'disconnected';

export function connectTelemetry(
  source: TelemetrySource,
  onHeatMap: (heatMap: HeatMap) => void,
  onConnectionChange: (state: ConnectionState) => void,
  onError: (message: string) => void,
): () => void {
  let stopped = false;
  let socket: WebSocket | null = null;
  let stopSource: (() => void) | null = null;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let connectTimer: ReturnType<typeof setTimeout> | null = null;
  let watchdog: ReturnType<typeof setInterval> | null = null;

  const open = () => {
    if (stopped) return;
    onConnectionChange('connecting');
    try {
      socket = new WebSocket(getTelemetryWebSocketUrl());
    } catch (error) {
      onError(error instanceof Error ? error.message : 'Unable to open telemetry connection.');
      retryTimer = setTimeout(open, 2000);
      return;
    }
    const activeSocket = socket;
    let waitingSince: number | null = null;
    connectTimer = setTimeout(() => {
      if (!stopped && socket === activeSocket && activeSocket.readyState !== WebSocket.OPEN) {
        onError('Backend connection timed out.');
        activeSocket.close();
      }
    }, 10000);
    activeSocket.onopen = () => {
      if (stopped || socket !== activeSocket) { activeSocket.close(); return; }
      if (connectTimer) clearTimeout(connectTimer);
      watchdog = setInterval(() => {
        if (waitingSince !== null && Date.now() - waitingSince >= 10000) {
          onError('Backend stopped responding. Reconnecting…');
          activeSocket.close();
        }
      }, 1000);
      onConnectionChange('connected');
      stopSource = source.start((packet) => {
        if (!stopped && activeSocket.readyState === WebSocket.OPEN) {
          if (activeSocket.bufferedAmount > 65536) { activeSocket.close(); return; }
          waitingSince ??= Date.now();
          activeSocket.send(JSON.stringify(packet));
        }
      });
    };
    activeSocket.onmessage = (event) => {
      if (stopped || socket !== activeSocket) return;
      try {
        const value: unknown = JSON.parse(String(event.data));
        if (!isHeatMap(value)) throw new Error('Unexpected heatmap response.');
        waitingSince = null;
        onHeatMap(value);
      } catch (error) {
        onError(error instanceof Error ? error.message : 'Invalid heatmap response.');
      }
    };
    activeSocket.onerror = () => {
      if (!stopped) onError('Telemetry connection failed. Check the backend URL and network.');
    };
    activeSocket.onclose = () => {
      if (stopped || socket !== activeSocket) return;
      if (connectTimer) clearTimeout(connectTimer);
      if (watchdog) clearInterval(watchdog);
      stopSource?.();
      stopSource = null;
      if (socket === activeSocket) socket = null;
      if (!stopped) {
        onConnectionChange('disconnected');
        retryTimer = setTimeout(open, 2000);
      }
    };
  };

  open();
  return () => {
    stopped = true;
    if (retryTimer) clearTimeout(retryTimer);
    if (connectTimer) clearTimeout(connectTimer);
    if (watchdog) clearInterval(watchdog);
    stopSource?.();
    stopSource = null;
    socket?.close();
    socket = null;
  };
}

function isHeatMap(value: unknown): value is HeatMap {
  if (!value || typeof value !== 'object') return false;
  const map = value as Partial<HeatMap>;
  return typeof map.timestamp === 'string'
    && typeof map.balanceScore === 'number'
    && Array.isArray(map.left?.sensors)
    && Array.isArray(map.right?.sensors);
}

export async function getStatistics(period: Period, timeZone = getTimeZone()): Promise<Statistics> {
  const url = `${getApiBaseUrl()}/api/v1/statistics/${period}?zone=${encodeURIComponent(timeZone)}&dataset=demo`;
  const response = await fetch(url, { signal: AbortSignal.timeout(10000) });
  if (!response.ok) throw new Error(`Statistics request failed (${response.status}).`);
  return (await response.json()) as Statistics;
}

async function getJson<T>(path: string, what: string): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, { signal: AbortSignal.timeout(10000) });
  if (response.status === 503) throw new Error('Analysis server offline.');
  if (!response.ok) throw new Error(`${what} request failed (${response.status}).`);
  return (await response.json()) as T;
}

/** Latest analysis of the current recording. Answered from backend memory, cheap to poll. */
export function getLiveAnalysis(): Promise<AnalysisLive> {
  return getJson<AnalysisLive>('/api/v1/analysis/live', 'Live analysis');
}

export function getAnalysisSessions(limit = 5): Promise<AnalysisSession[]> {
  return getJson<AnalysisSession[]>(`/api/v1/analysis/sessions?limit=${limit}`, 'Sessions');
}

export function getSessionReport(sessionId: string): Promise<AnalysisReport> {
  return getJson<AnalysisReport>(`/api/v1/analysis/sessions/${encodeURIComponent(sessionId)}/report`, 'Session report');
}
