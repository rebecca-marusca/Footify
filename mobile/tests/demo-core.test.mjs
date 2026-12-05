import assert from 'node:assert/strict';
import { test } from 'node:test';
import { DEFAULT_SETTINGS, decodePayload, demoScale, isFresh, mixedPacket, rawJsonLine, simulationPacket, validateSettings } from '../src/telemetry/demo-core.ts';

const frame = { schemaVersion: 1, deviceId: 'esp32', firmwareProfile: 'hw', receivedAt: '2026-12-05T12:00:00Z', receivedMonotonicMs: 1000, rawAdc: [4095, 0], deviceTimestampMs: 99 };

test('decodes both little endian payloads, including typed-array offsets', () => {
  assert.deepEqual(decodePayload(Uint8Array.from([0x34, 0x12, 0xff, 0xff]), 'main'), { rawAdc: [4660, 65535] });
  const backing = Uint8Array.from([77, 255, 255, 255, 255, 1, 0, 2, 0, 88]);
  assert.deepEqual(decodePayload(backing.subarray(1, 9), 'hw'), { rawAdc: [1, 2], deviceTimestampMs: 4294967295 });
  assert.equal(decodePayload(new Uint8Array(8), 'hw').deviceTimestampMs, 0);
  assert.throws(() => decodePayload(new Uint8Array(4), 'hw'));
  assert.throws(() => decodePayload(new Uint8Array(8), 'main'));
  assert.throws(() => decodePayload(new Uint8Array(4), 'other'));
});

test('reference scaling clamps and supports sensors whose ADC falls under load', () => {
  const a = { ...DEFAULT_SETTINGS.assignments[0], released: 100, pressed: 1100 };
  assert.equal(demoScale(600, a), 2500);
  assert.equal(demoScale(0, a), 0);
  assert.equal(demoScale(65535, a), 5000);
  assert.equal(demoScale(100, { ...a, released: 1100, pressed: 100 }), 5000);
  assert.throws(() => validateSettings({ ...DEFAULT_SETTINGS, assignments: [a, a] }));
  assert.throws(() => validateSettings({ ...DEFAULT_SETTINGS, assignments: [{ ...a, pressed: 100 }, DEFAULT_SETTINGS.assignments[1]] }));
  assert.throws(() => validateSettings({ ...DEFAULT_SETTINGS, assignments: [{ ...a, pressed: NaN }, DEFAULT_SETTINGS.assignments[1]] }));
});

test('mixed composition replaces exactly two assigned positions and is reproducible', () => {
  const t = Date.parse(frame.receivedAt) + 100;
  const baseline = simulationPacket('balanced', 1, t, 'UTC');
  const mixed = mixedPacket(DEFAULT_SETTINGS, frame, 'balanced', 1, t, 1100, 'UTC');
  assert.equal(mixed.source.mode, 'mixed');
  assert.deepEqual(mixed.source.physicalReadings.map(r => r.rawAdc), [4095, 0]);
  assert.equal(mixed.left[0].rawGrams, 5000);
  assert.equal(mixed.left[3].rawGrams, 0);
  assert.deepEqual(mixed.right, baseline.right);
  for (const i of [1, 2, 4]) assert.deepEqual(mixed.left[i], baseline.left[i]);
  assert.deepEqual(mixed, mixedPacket(DEFAULT_SETTINGS, frame, 'balanced', 1, t, 1100, 'UTC'));
});

test('freshness depends on actual receipt, never generated ticks or firmware clock rollover', () => {
  assert.equal(isFresh(frame, 3999), true);
  assert.equal(isFresh(frame, 4000), false);
  assert.equal(isFresh(frame, 999), false);
  assert.equal(isFresh(null, 1000), false);
  assert.equal(mixedPacket(DEFAULT_SETTINGS, frame, 'balanced', 100, Date.parse(frame.receivedAt) + 3000, 4000, 'UTC'), null);
  assert.equal(isFresh({ ...frame, deviceTimestampMs: 0 }, 1100), true);
});

test('training export whitelists original physical values only', () => {
  const exported = JSON.parse(rawJsonLine({ ...frame, synthetic: [3, 4], balanceScore: 100 }));
  assert.deepEqual(exported.rawAdc, [4095, 0]);
  assert.equal(exported.synthetic, undefined);
  assert.equal(exported.balanceScore, undefined);
  assert.equal(exported.deviceTimestampMs, 99);
  assert.equal(rawJsonLine(frame).endsWith('\n'), true);
});
