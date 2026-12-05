import assert from 'node:assert/strict';
import { test } from 'node:test';
import { startBle } from '../src/telemetry/ble-source.ts';

const settle = async () => { for (let i = 0; i < 10; i++) await Promise.resolve(); };
function fixture() {
  const counts = { scans: 0, subscriptions: 0, removed: 0, connects: 0, destroyed: 0 };
  const device = {
    id: 'real-device',
    async connect() { counts.connects++; return this; },
    async discoverAllServicesAndCharacteristics() {},
    async cancelConnection() {},
    onDisconnected(callback) { this.disconnect = callback; return { remove() {} }; },
    monitorCharacteristicForService(_service, _characteristic, callback) {
      counts.subscriptions++; this.notification = callback;
      return { remove() { counts.removed++; } };
    },
  };
  const manager = {
    onStateChange(callback) { this.stateCallback = callback; callback('PoweredOn'); return { remove() {} }; },
    async startDeviceScan(_services, _options, callback) { counts.scans++; this.scanCallback = callback; },
    async stopDeviceScan() {},
    async destroy() { counts.destroyed++; },
  };
  return { manager, device, counts };
}

test('one BLE connection/subscription, raw values decoded, cleanup ignores late notifications', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { manager, device, counts } = fixture();
  const frames = [], states = [];
  const stop = startBle('main', f => frames.push(f), s => states.push(s), () => {}, async () => manager);
  await settle();
  manager.scanCallback(null, device);
  manager.scanCallback(null, device);
  await settle();
  assert.equal(counts.connects, 1);
  assert.equal(counts.subscriptions, 1);
  device.notification(null, { value: Buffer.from([1, 0, 255, 15]).toString('base64') });
  assert.deepEqual(frames[0].rawAdc, [1, 4095]);
  stop();
  device.notification(null, { value: Buffer.from([2, 0, 3, 0]).toString('base64') });
  manager.scanCallback(null, device);
  t.mock.timers.tick(20000);
  assert.equal(frames.length, 1);
  assert.equal(counts.subscriptions, 1);
  assert.equal(counts.removed, 1);
  assert.equal(counts.destroyed, 1);
});

test('disconnect clears live data and reconnects once; malformed bytes never become frames', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { manager, device, counts } = fixture();
  const frames = [], states = [];
  let losses = 0;
  const stop = startBle('hw', f => frames.push(f), s => states.push(s), () => { losses++; }, async () => manager);
  await settle(); manager.scanCallback(null, device); await settle();
  device.notification(null, { value: Buffer.from([1, 2]).toString('base64') });
  assert.equal(frames.length, 0);
  assert.ok(states.includes('error'));
  assert.equal(losses, 1);
  device.disconnect();
  t.mock.timers.tick(2000); await settle();
  assert.equal(counts.scans, 2);
  manager.scanCallback(null, device); await settle();
  assert.equal(counts.subscriptions, 2);
  assert.equal(counts.removed, 1);
  stop();
});

test('permission denial and Bluetooth off do not scan; disposal during native loading destroys manager', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const { manager, counts } = fixture();
  manager.onStateChange = function(callback) { this.stateCallback = callback; callback('Unauthorized'); return { remove() {} }; };
  const states = [];
  const stop = startBle('main', () => {}, s => states.push(s), () => {}, async () => manager);
  await settle();
  assert.equal(counts.scans, 0);
  assert.ok(states.includes('denied'));
  manager.stateCallback('PoweredOff');
  t.mock.timers.tick(10000);
  assert.equal(counts.scans, 0);
  stop();

  const other = fixture();
  let resolve;
  const later = new Promise(r => { resolve = r; });
  const stopEarly = startBle('main', () => {}, () => {}, () => {}, () => later);
  stopEarly(); resolve(other.manager); await settle();
  assert.equal(other.counts.scans, 0);
  assert.equal(other.counts.destroyed, 1);
});
