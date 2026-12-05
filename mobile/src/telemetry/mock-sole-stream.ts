import { simulationPacket } from './demo-core';
import type { DemoScenario } from './demo-core';
import type { TelemetrySource } from './types';

export type MockScenario = DemoScenario;
export function createMockSoleStream(scenario: MockScenario, timeZone: string): TelemetrySource {
  return { start(emit) {
    let sequence = 0;
    let lastTimestamp = 0;
    const send = () => {
      lastTimestamp = Math.max(Date.now(), lastTimestamp + 1);
      emit(simulationPacket(scenario, sequence++, lastTimestamp, timeZone));
    };
    send();
    const timer = setInterval(send, 100);
    return () => clearInterval(timer);
  } };
}
