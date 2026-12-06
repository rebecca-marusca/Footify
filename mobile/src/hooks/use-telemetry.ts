import { useEffect, useRef, useState } from 'react';
import { AppState, Platform } from 'react-native';

import { connectTelemetry } from '@/telemetry/api';
import type { ConnectionState } from '@/telemetry/api';
import { getTimeZone } from '@/telemetry/config';
import { startBle } from '@/telemetry/ble-source';
import type { BleStatus } from '@/telemetry/ble-source';
import { DEFAULT_SETTINGS, DEFAULT_SIMULATION, isFresh, mixedPacket, validateSettings } from '@/telemetry/demo-core';
import type { DemoSettings, RawFrame } from '@/telemetry/demo-core';
import type { HeatMap } from '@/telemetry/types';

let savedSettings: DemoSettings = DEFAULT_SETTINGS;

export function useTelemetry() {
  const [heatMap, setHeatMap] = useState<HeatMap | null>(null);
  const [connection, setConnection] = useState<ConnectionState>('connecting');
  const [error, setError] = useState<string | null>(null);
  const [settings, setSettings] = useState(savedSettings);
  const [bleEnabled, setBleEnabled] = useState(true);
  const [foreground, setForeground] = useState(AppState.currentState === 'active');
  const [bleState, setBleState] = useState<BleStatus>('disconnected');
  const [bleMessage, setBleMessage] = useState<string | undefined>();
  const [raw, setRaw] = useState<RawFrame | null>(null);
  const latest = useRef<RawFrame | null>(null);
  const [fresh, setFresh] = useState(false);

  useEffect(() => {
    const sub = AppState.addEventListener('change', state => setForeground(state === 'active'));
    return () => sub.remove();
  }, []);

  useEffect(() => {
    if (!foreground || !bleEnabled) return;
    if (Platform.OS === 'web') return;
    let active = true;
    const stop = startBle(settings.profile, frame => {
      latest.current = frame;
      setRaw(frame);
      setFresh(true);
    }, (state, message) => { if (active) { setBleState(state); setBleMessage(message); } }, () => {
      latest.current = null;
      if (active) { setRaw(null); setFresh(false); setHeatMap(null); }
    });
    return () => { active = false; stop(); latest.current = null; };
  }, [settings.profile, foreground, bleEnabled]);

  useEffect(() => {
    const timer = setInterval(() => {
      const current = isFresh(latest.current, performance.now());
      setFresh(current);
      if (!current) setHeatMap(null);
    }, 100);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!foreground || !bleEnabled) return;
    return connectTelemetry(
      { start(emit) {
        let sequence = 0;
        let timestamp = 0;
        const tick = () => {
          timestamp = Math.max(Date.now(), timestamp + 1);
          const frame = latest.current;
          const packet = frame && mixedPacket(settings, frame, DEFAULT_SIMULATION, sequence, timestamp, performance.now(), getTimeZone());
          if (packet) { emit(packet); sequence++; }
        };
        tick();
        const timer = setInterval(tick, 100);
        return () => clearInterval(timer);
      } },
      value => { if (isFresh(latest.current, performance.now())) setHeatMap(value); },
      (state) => { setConnection(state); if (state === 'connected') setError(null); else setHeatMap(null); },
      setError,
    );
  }, [settings, foreground, bleEnabled]);

  const applySettings = (value: DemoSettings) => {
    validateSettings(value);
    savedSettings = value;
    setSettings(value);
  };
  const toggleBle = () => {
    if (bleEnabled) {
      latest.current = null;
      setRaw(null);
      setFresh(false);
      setHeatMap(null);
    }
    setBleEnabled(enabled => !enabled);
  };
  return { heatMap: foreground && connection === 'connected' && fresh ? heatMap : null,
    connection: foreground ? connection : 'disconnected', error, settings, applySettings,
    bleState: !bleEnabled || !foreground ? 'disconnected' : Platform.OS === 'web' ? 'error' : bleState,
    bleMessage: !bleEnabled ? 'Bluetooth scanning is stopped.' : Platform.OS === 'web' ? 'Use the rebuilt iPhone app for BLE.' : bleMessage,
    bleEnabled, toggleBle, raw: bleEnabled ? raw : null, fresh: bleEnabled && foreground && fresh, foreground };
}
