import assert from 'node:assert/strict';
import { test } from 'node:test';
import { connectTelemetry } from '../src/telemetry/api.ts';

class Socket {
  static OPEN = 1;
  static instances = [];
  readyState = 0;
  bufferedAmount = 0;
  sent = [];
  constructor() { Socket.instances.push(this); }
  open() { this.readyState = 1; this.onopen?.(); }
  send(value) { this.sent.push(value); }
  close() { this.readyState = 3; this.onclose?.(); }
}

test('reconnect starts one source; disposed and late sockets cannot restart it', t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'setInterval', 'Date'] });
  t.mock.property(globalThis, 'WebSocket', Socket);
  process.env.EXPO_PUBLIC_FOOTIFY_API_URL = 'http://localhost:8080';
  Socket.instances = [];
  let starts = 0, stops = 0;
  const stop = connectTelemetry({ start(emit) { starts++; emit({ sequence: 0 }); return () => { stops++; }; } }, () => {}, () => {}, () => {});
  const first = Socket.instances[0];
  first.open();
  assert.equal(starts, 1);
  first.close();
  assert.equal(stops, 1);
  t.mock.timers.tick(2000);
  const second = Socket.instances[1];
  second.open();
  assert.equal(starts, 2);
  first.onclose();
  assert.equal(stops, 1);
  stop();
  assert.equal(stops, 2);
  second.onopen();
  t.mock.timers.tick(20000);
  assert.equal(starts, 2);
  assert.equal(Socket.instances.length, 2);
});

test('nonresponding backend closes and reconnects instead of appearing healthy', t => {
  t.mock.timers.enable({ apis: ['setTimeout', 'setInterval', 'Date'] });
  t.mock.property(globalThis, 'WebSocket', Socket);
  process.env.EXPO_PUBLIC_FOOTIFY_API_URL = 'http://localhost:8080';
  Socket.instances = [];
  const errors = [];
  const stop = connectTelemetry({ start(emit) { emit({ sequence: 0 }); return () => {}; } }, () => {}, () => {}, message => errors.push(message));
  Socket.instances[0].open();
  t.mock.timers.tick(10000);
  assert.equal(Socket.instances[0].readyState, 3);
  assert.ok(errors.some(e => e.includes('stopped responding')));
  stop();
});
