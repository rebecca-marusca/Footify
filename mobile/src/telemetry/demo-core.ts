import { SENSOR_IDS } from './types.ts';
import type { FootSide, SensorId, SensorPacket } from './types.ts';

export type FirmwareProfile = 'main' | 'hw';
export type DemoScenario = 'balanced' | 'heel heavy' | 'forefoot heavy' | 'overloaded';
export type SensorLevels = Record<SensorId, number>;
export type SimulationSetup =
  | { kind: 'scenarios'; legs: Record<FootSide, DemoScenario> }
  | { kind: 'manual'; levels: Record<FootSide, SensorLevels> };
export const DEFAULT_SIMULATION = { kind: 'scenarios', legs: { left: 'balanced', right: 'balanced' } } satisfies SimulationSetup;
export const DEFAULT_MANUAL_LEVELS: Record<FootSide, SensorLevels> = {
  left: { heel: 40, midfoot_medial: 20, midfoot_lateral: 20, forefoot_medial: 20, forefoot_lateral: 20 },
  right: { heel: 40, midfoot_medial: 20, midfoot_lateral: 20, forefoot_medial: 20, forefoot_lateral: 20 },
};
export type Assignment = { side: FootSide; sensorId: SensorId; released: number; pressed: number };
export type DemoSettings = { profile: FirmwareProfile; assignments: [Assignment, Assignment] };
export const DEFAULT_SETTINGS: DemoSettings = {
  profile: 'hw',
  assignments: [
    { side: 'left', sensorId: 'heel', released: 0, pressed: 4095 },
    { side: 'left', sensorId: 'forefoot_medial', released: 0, pressed: 4095 },
  ],
};
export const STALE_MS = 3000;
export const SERVICE_UUID = '4fafc201-1fb5-459e-8fcc-c5c9c331914b';
export const CHARACTERISTIC_UUID = '1b9a473a-4493-4536-8b2b-9d4133488256';
export type RawFrame = {
  schemaVersion: 1;
  deviceId: string;
  firmwareProfile: FirmwareProfile;
  receivedAt: string;
  receivedMonotonicMs: number;
  deviceTimestampMs?: number;
  rawAdc: [number, number];
};

export function decodePayload(bytes: Uint8Array, profile: FirmwareProfile) {
  if (profile !== 'main' && profile !== 'hw') throw new Error('Unknown firmware profile');
  const expected = profile === 'hw' ? 8 : 4;
  if (bytes.length !== expected) throw new Error(`Expected ${expected} BLE bytes for ${profile}; received ${bytes.length}. Check firmware profile.`);
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const offset = profile === 'hw' ? 4 : 0;
  // Firmware ticks may wrap/reset. Freshness uses the phone's monotonic clock.
  return {
    rawAdc: [view.getUint16(offset, true), view.getUint16(offset + 2, true)] as [number, number],
    ...(profile === 'hw' ? { deviceTimestampMs: view.getUint32(0, true) } : {}),
  };
}

export function validateSettings(settings: DemoSettings) {
  if (!['main', 'hw'].includes(settings.profile) || settings.assignments.length !== 2) throw new Error('Invalid device settings');
  const positions = new Set<string>();
  for (const a of settings.assignments) {
    if (!['left', 'right'].includes(a.side) || !SENSOR_IDS.includes(a.sensorId)) throw new Error('Choose a valid sensor position');
    if (![a.released, a.pressed].every(v => Number.isInteger(v) && v >= 0 && v <= 65535)) throw new Error('Reference values must be integers from 0 to 65535');
    if (a.released === a.pressed) throw new Error('Released and pressed references must differ');
    positions.add(`${a.side}:${a.sensorId}`);
  }
  if (positions.size !== 2) throw new Error('Assign the sensors to two different positions');
}

export function demoScale(raw: number, assignment: Assignment) {
  if (!Number.isFinite(raw) || assignment.pressed === assignment.released) throw new Error('Invalid demo scaling');
  return Math.max(0, Math.min(1, (raw - assignment.released) / (assignment.pressed - assignment.released))) * 5000;
}

const BASE: Record<DemoScenario, number[]> = {
  balanced: [2000, 900, 900, 1000, 1000],
  'heel heavy': [3600, 400, 400, 700, 700],
  'forefoot heavy': [300, 400, 400, 2350, 2350],
  overloaded: [4600, 3600, 3600, 3600, 3600],
};

export function simulationPacket(input: DemoScenario | SimulationSetup, sequence: number, timestamp: number, timeZone: string): SensorPacket {
  const setup: SimulationSetup = typeof input === 'string'
    ? { kind: 'scenarios', legs: input === 'overloaded' ? { left: input, right: 'balanced' } : { left: input, right: input } }
    : input;
  const readings = (side: FootSide) => SENSOR_IDS.map((sensorId, i) => ({
    sensorId,
    rawGrams: setup.kind === 'manual'
      ? Math.max(0, Math.min(100, setup.levels[side][sensorId])) * 50
      : BASE[setup.legs[side]][i],
  }));
  return {
    sequence, timestamp: new Date(timestamp).toISOString(), timeZone, source: { mode: 'simulation' },
    left: readings('left'), right: readings('right'),
  };
}

export function isFresh(frame: RawFrame | null, now: number) {
  return frame !== null && now >= frame.receivedMonotonicMs && now - frame.receivedMonotonicMs < STALE_MS;
}

export function mixedPacket(settings: DemoSettings, frame: RawFrame, scenario: DemoScenario | SimulationSetup, sequence: number, timestamp: number, monotonicNow: number, timeZone: string): SensorPacket | null {
  validateSettings(settings);
  if (!isFresh(frame, monotonicNow)) return null;
  const packet = simulationPacket(scenario, sequence, timestamp, timeZone);
  const physicalReadings = settings.assignments.map((a, i) => {
    packet[a.side].find(s => s.sensorId === a.sensorId)!.rawGrams = demoScale(frame.rawAdc[i], a);
    return { side: a.side, sensorId: a.sensorId, rawAdc: frame.rawAdc[i] };
  });
  packet.source = {
    mode: 'mixed', deviceId: frame.deviceId, firmwareProfile: frame.firmwareProfile,
    receivedAt: frame.receivedAt, deviceTimestampMs: frame.deviceTimestampMs, physicalReadings,
  };
  return packet;
}

export function rawJsonLine(frame: RawFrame) {
  // Whitelist only captured fields, never composed demo values or interpretations.
  return JSON.stringify({ schemaVersion: 1, deviceId: frame.deviceId, firmwareProfile: frame.firmwareProfile,
    receivedAt: frame.receivedAt, receivedMonotonicMs: frame.receivedMonotonicMs,
    deviceTimestampMs: frame.deviceTimestampMs, rawAdc: frame.rawAdc }) + '\n';
}
