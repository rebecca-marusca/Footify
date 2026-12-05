const DEFAULT_TIME_ZONE = 'Europe/Bucharest';

export function getTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || DEFAULT_TIME_ZONE;
}

export function getApiBaseUrl(): string {
  const value = process.env.EXPO_PUBLIC_FOOTIFY_API_URL?.trim().replace(/\/+$/, '');
  if (!value || !/^https?:\/\/[^/]+/i.test(value)) {
    throw new Error('Set EXPO_PUBLIC_FOOTIFY_API_URL to the backend URL reachable from this phone.');
  }
  return value;
}

export function getTelemetryWebSocketUrl(baseUrl = getApiBaseUrl()): string {
  return `${baseUrl.replace(/^http/i, 'ws')}/ws/telemetry`;
}
