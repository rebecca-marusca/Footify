import { useEffect, useRef, useState } from 'react';
import { AppState, Platform } from 'react-native';

import { connectTelemetry } from '@/telemetry/api';
import type { ConnectionState } from '@/telemetry/api';
import { getTimeZone } from '@/telemetry/config';
import { startBle } from '@/telemetry/ble-source';
import type { BleStatus } from '@/telemetry/ble-source';
import { DEFAULT_SETTINGS, isFresh, mixedPacket, simulationPacket, validateSettings } from '@/telemetry/demo-core';
import type { DemoSettings, RawFrame, SimulationSetup } from '@/telemetry/demo-core';
import { exportRawCapture, recordRaw, rawCaptureCount } from '@/telemetry/raw-capture';
import type { HeatMap } from '@/telemetry/types';

let savedSettings: DemoSettings = DEFAULT_SETTINGS;

export function useTelemetry(scenarios: SimulationSetup, manual: SimulationSetup) {
  const [heatMap, setHeatMap] = useState<HeatMap | null>(null);
  const [connection, setConnection] = useState<ConnectionState>('connecting');
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<'simulation' | 'manual' | 'mixed'>('simulation');
  const [settings, setSettings] = useState(savedSettings);
  const [foreground, setForeground] = useState(AppState.currentState === 'active');
  const [bleState, setBleState] = useState<BleStatus>('disconnected');
  const [bleMessage, setBleMessage] = useState<string | undefined>();
  const [raw, setRaw] = useState<RawFrame | null>(null);
  const latest = useRef<RawFrame | null>(null);
  const [fresh, setFresh] = useState(false);
  const [captureCount, setCaptureCount] = useState(rawCaptureCount());
  const [captureError, setCaptureError] = useState<string | null>(null);
  const simulation = mode === 'manual' ? manual : scenarios;

  useEffect(() => {
    const sub = AppState.addEventListener('change', state => setForeground(state === 'active'));
    return () => sub.remove();
  }, []);

  useEffect(() => {
    if (mode !== 'mixed' || !foreground) return;
    if (Platform.OS === 'web') return;
    let active = true;
    const stop = startBle(settings.profile, frame => {
      latest.current = frame;
      setRaw(frame);
      setFresh(true);
      void recordRaw(frame).then(() => {
        if (active) { setCaptureCount(rawCaptureCount()); setCaptureError(null); }
      }).catch(cause => { if (active) setCaptureError(`Raw capture failed: ${String(cause)}`); });
    }, (state, message) => { if (active) { setBleState(state); setBleMessage(message); } }, () => {
      latest.current = null;
      if (active) { setRaw(null); setFresh(false); setHeatMap(null); }
    });
    return () => { active = false; stop(); latest.current = null; };
  }, [mode, settings.profile, foreground]);

  useEffect(() => {
    const timer = setInterval(() => {
      const current = isFresh(latest.current, performance.now());
      setFresh(current);
      if (mode === 'mixed' && !current) setHeatMap(null);
    }, 100);
    return () => clearInterval(timer);
  }, [mode]);

  useEffect(() => {
    if (!foreground) return;
    return connectTelemetry(
      { start(emit) {
        let sequence = 0;
        let timestamp = 0;
        const tick = () => {
          timestamp = Math.max(Date.now(), timestamp + 1);
          const frame = latest.current;
          const packet = mode !== 'mixed'
            ? simulationPacket(simulation, sequence, timestamp, getTimeZone())
            : frame && mixedPacket(settings, frame, scenarios, sequence, timestamp, performance.now(), getTimeZone());
          if (packet) { emit(packet); sequence++; }
        };
        tick();
        const timer = setInterval(tick, 100);
        return () => clearInterval(timer);
      } },
      value => { if (mode !== 'mixed' || isFresh(latest.current, performance.now())) setHeatMap(value); },
      (state) => { setConnection(state); if (state === 'connected') setError(null); else setHeatMap(null); },
      setError,
    );
  }, [simulation, scenarios, mode, settings, foreground]);

  const applySettings = (value: DemoSettings) => {
    validateSettings(value);
    savedSettings = value;
    setSettings(value);
  };
  const exportCapture = async () => {
    try { await exportRawCapture(); setCaptureError(null); }
    catch (cause) { setCaptureError(cause instanceof Error ? cause.message : 'Export failed'); }
  };
  return { heatMap: foreground && connection === 'connected' && (mode !== 'mixed' || fresh) ? heatMap : null,
    connection: foreground ? connection : 'disconnected', error, mode, setMode, settings, applySettings,
    bleState: Platform.OS === 'web' ? 'error' : mode === 'mixed' && foreground ? bleState : 'disconnected',
    bleMessage: Platform.OS === 'web' ? 'Use the rebuilt iPhone app for BLE.' : bleMessage,
    raw, fresh: foreground && fresh, foreground, captureCount, captureError, exportCapture };
}
