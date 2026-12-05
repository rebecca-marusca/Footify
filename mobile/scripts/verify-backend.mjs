const baseUrl = (process.env.FOOTIFY_TEST_BACKEND_URL || 'http://127.0.0.1:8080').replace(/\/+$/, '');
const zone = 'Europe/Bucharest';
const sensorIds = ['heel', 'midfoot_medial', 'midfoot_lateral', 'forefoot_medial', 'forefoot_lateral'];
const scenarios = [
  ['balanced', [2000, 900, 900, 1000, 1000], [2000, 900, 900, 1000, 1000]],
  ['heel heavy', [3200, 300, 300, 200, 200], [3200, 300, 300, 200, 200]],
  ['forefoot heavy', [200, 300, 300, 1600, 1600], [200, 300, 300, 1600, 1600]],
  ['overloaded', [5000, 5000, 5000, 2000, 2000], [2000, 900, 900, 1000, 1000]],
];

const wsUrl = `${baseUrl.replace(/^http/i, 'ws')}/ws/telemetry`;
const responses = await new Promise((resolve, reject) => {
  const socket = new WebSocket(wsUrl);
  const received = [];
  const timer = setTimeout(() => { socket.close(); reject(new Error('Timed out waiting for heatmaps.')); }, 10000);
  socket.onerror = () => { clearTimeout(timer); reject(new Error(`Unable to connect to ${wsUrl}`)); };
  socket.onclose = () => {
    if (received.length < 40) { clearTimeout(timer); reject(new Error(`WebSocket closed after ${received.length} heatmaps.`)); }
  };
  socket.onopen = () => {
    const start = Date.now() - 3900;
    let sequence = 0;
    for (const [, leftGrams, rightGrams] of scenarios) {
      for (let frame = 0; frame < 10; frame++) {
        const left = sensorIds.map((sensorId, index) => ({ sensorId, rawGrams: leftGrams[index] }));
        const right = sensorIds.map((sensorId, index) => ({ sensorId, rawGrams: rightGrams[index] }));
        socket.send(JSON.stringify({ timestamp: new Date(start + sequence * 100).toISOString(), sequence, timeZone: zone, left, right, source: { mode: 'simulation' } }));
        sequence++;
      }
    }
  };
  socket.onmessage = (event) => {
    const heatMap = JSON.parse(String(event.data));
    received.push(heatMap);
    if (received.length === 40) { clearTimeout(timer); socket.close(); resolve(received); }
  };
});

scenarios.forEach(([expected], index) => {
  const actual = responses[index * 10].left.status;
  if (actual !== expected) throw new Error(`Expected ${expected}, got ${actual}`);
});
if (responses.some((map) => !Number.isFinite(map.balanceScore) || map.left.sensors.length !== 5 || map.right.sensors.length !== 5)) {
  throw new Error('Invalid heatmap output.');
}

const flush = await fetch(`${baseUrl}/api/v1/demo/replay`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scenario: 'balanced', count: 1 }),
});
if (!flush.ok) throw new Error(`Demo flush failed (${flush.status}).`);

for (const period of ['day', 'week', 'month']) {
  const response = await fetch(`${baseUrl}/api/v1/statistics/${period}?zone=${encodeURIComponent(zone)}&dataset=demo`);
  if (!response.ok) throw new Error(`${period} statistics failed (${response.status}).`);
  const stats = await response.json();
  if (stats.sampleCount < 40 || stats.avgBalanceScore == null || stats.improvementToLast !== null) {
    throw new Error(`Unexpected ${period} statistics: ${JSON.stringify(stats)}`);
  }
  console.log(`${period}: ${stats.sampleCount} samples, ${stats.avgBalanceScore.toFixed(1)}% balance, no prior-period comparison`);
}
console.log('WebSocket heatmaps passed for all four mock states.');

const realStats = await (await fetch(`${baseUrl}/api/v1/statistics/day?zone=${encodeURIComponent(zone)}`)).json();
if (realStats.dataset !== 'real' || realStats.sampleCount !== 0) throw new Error('Demo inputs leaked into real statistics (run against a fresh demo backend).');

async function exchange(payload, expectedClose = false) {
  return new Promise((resolve, reject) => {
    const socket = new WebSocket(wsUrl);
    let received = false;
    const timer = setTimeout(() => { socket.close(); reject(new Error('Exchange timed out')); }, 5000);
    socket.onopen = () => socket.send(typeof payload === 'string' ? payload : JSON.stringify(payload));
    socket.onerror = () => { clearTimeout(timer); reject(new Error('WebSocket transport error')); };
    socket.onmessage = event => {
      received = true;
      clearTimeout(timer);
      if (expectedClose) { socket.close(); reject(new Error('Invalid payload was accepted')); }
      else { resolve(JSON.parse(event.data)); socket.close(); }
    };
    socket.onclose = event => {
      clearTimeout(timer);
      if (expectedClose && event.code === 1007) resolve(event.code);
      else if (expectedClose) reject(new Error(`Unexpected close code ${event.code}`));
      else if (!received) reject(new Error(`Closed before response: ${event.code}`));
    };
  });
}
const now = new Date().toISOString();
const readings = sensorIds.map(sensorId => ({ sensorId, rawGrams: 1000 }));
const mixed = { timestamp: now, sequence: 0, timeZone: zone, left: readings, right: readings,
  source: { mode: 'mixed', deviceId: 'integration-esp32', firmwareProfile: 'hw', receivedAt: now, deviceTimestampMs: 4294967295,
    physicalReadings: [{ side: 'left', sensorId: 'heel', rawAdc: 123 }, { side: 'left', sensorId: 'forefoot_medial', rawAdc: 456 }] } };
const response = await exchange(mixed);
if (response.source.mode !== 'mixed' || response.source.physicalReadings[1].rawAdc !== 456) throw new Error('Physical source metadata was lost');
await exchange({ ...mixed, source: { ...mixed.source, receivedAt: new Date(Date.parse(now) - 3000).toISOString() } }, true);
await exchange('not-json', true);
await exchange({ ...mixed, left: [] }, true);
const invalidDataset = await fetch(`${baseUrl}/api/v1/statistics/day?dataset=unknown`);
if (invalidDataset.status !== 400) throw new Error('Invalid dataset was not rejected');
console.log('Mixed metadata, stale/malformed input rejection, and real/demo isolation passed.');
