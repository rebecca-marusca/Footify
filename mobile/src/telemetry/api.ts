import { getApiBaseUrl, getTelemetryWebSocketUrl, getTimeZone } from './config';
import type { HeatMap, Period, Statistics, TelemetrySource } from './types';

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
    activeSocket.onopen = () => {
      onConnectionChange('connected');
      stopSource = source.start((packet) => {
        if (activeSocket.readyState === WebSocket.OPEN) activeSocket.send(JSON.stringify(packet));
      });
    };
    activeSocket.onmessage = (event) => {
      try {
        const value: unknown = JSON.parse(String(event.data));
        if (!isHeatMap(value)) throw new Error('Unexpected heatmap response.');
        onHeatMap(value);
      } catch (error) {
        onError(error instanceof Error ? error.message : 'Invalid heatmap response.');
      }
    };
    activeSocket.onerror = () => {
      if (!stopped) onError('Telemetry connection failed. Check the backend URL and network.');
    };
    activeSocket.onclose = () => {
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
  const url = `${getApiBaseUrl()}/api/v1/statistics/${period}?zone=${encodeURIComponent(timeZone)}`;
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Statistics request failed (${response.status}).`);
  return (await response.json()) as Statistics;
}
