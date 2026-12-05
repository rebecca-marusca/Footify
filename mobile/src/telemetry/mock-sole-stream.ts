import { SENSOR_IDS } from './types';
import type { SensorPacket, TelemetrySource } from './types';

export type MockScenario = 'balanced' | 'heel heavy' | 'forefoot heavy' | 'overloaded';

const BASE_GRAMS: Record<MockScenario, readonly number[]> = {
  balanced: [2000, 900, 900, 1000, 1000],
  'heel heavy': [3200, 300, 300, 200, 200],
  'forefoot heavy': [200, 300, 300, 1600, 1600],
  overloaded: [5000, 5000, 5000, 2000, 2000],
};

export function createMockSoleStream(scenario: MockScenario, timeZone: string): TelemetrySource {
  let sequence = 0;
  let lastTimestamp = 0;
  let frame = 0;

  return {
    start(emit) {
      const send = () => {
        const wobble = (frame % 5) * 5;
        const left = BASE_GRAMS[scenario].map((grams) => Math.min(5000, grams + wobble));
        const right = BASE_GRAMS[scenario].map((grams, index) =>
          Math.min(5000, grams * (scenario === 'balanced' ? 1 : index % 2 === 0 ? 0.92 : 1.08) + wobble),
        );
        lastTimestamp = Math.max(Date.now(), lastTimestamp + 1);
        const packet: SensorPacket = {
          timestamp: new Date(lastTimestamp).toISOString(),
          sequence: sequence++,
          timeZone,
          left: SENSOR_IDS.map((sensorId, index) => ({ sensorId, rawGrams: left[index] })),
          right: SENSOR_IDS.map((sensorId, index) => ({ sensorId, rawGrams: right[index] })),
        };
        frame++;
        emit(packet);
      };

      send();
      const timer = setInterval(send, 100);
      return () => clearInterval(timer);
    },
  };
}
