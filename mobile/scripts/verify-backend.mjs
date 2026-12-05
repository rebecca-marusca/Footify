const baseUrl = (process.env.FOOTIFY_TEST_BACKEND_URL || 'http://127.0.0.1:8080').replace(/\/+$/, '');
const zone = 'Europe/Bucharest';
const sensorIds = ['heel', 'midfoot_medial', 'midfoot_lateral', 'forefoot_medial', 'forefoot_lateral'];
const scenarios = [
  ['balanced', [2000, 900, 900, 1000, 1000]],
  ['heel heavy', [3200, 300, 300, 200, 200]],
  ['forefoot heavy', [200, 300, 300, 1600, 1600]],
  ['overloaded', [5000, 5000, 5000, 2000, 2000]],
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
    for (const [, grams] of scenarios) {
      for (let frame = 0; frame < 10; frame++) {
        const sensors = sensorIds.map((sensorId, index) => ({ sensorId, rawGrams: grams[index] }));
        socket.send(JSON.stringify({ timestamp: new Date(start + sequence * 100).toISOString(), sequence, timeZone: zone, left: sensors, right: sensors }));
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
  const response = await fetch(`${baseUrl}/api/v1/statistics/${period}?zone=${encodeURIComponent(zone)}`);
  if (!response.ok) throw new Error(`${period} statistics failed (${response.status}).`);
  const stats = await response.json();
  if (stats.sampleCount < 40 || stats.avgBalanceScore == null || stats.improvementToLast !== null) {
    throw new Error(`Unexpected ${period} statistics: ${JSON.stringify(stats)}`);
  }
  console.log(`${period}: ${stats.sampleCount} samples, ${stats.avgBalanceScore.toFixed(1)}% balance, no prior-period comparison`);
}
console.log('WebSocket heatmaps passed for all four mock states.');
