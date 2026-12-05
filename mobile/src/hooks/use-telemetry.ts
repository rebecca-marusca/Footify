import { useEffect, useState } from 'react';

import { connectTelemetry } from '@/telemetry/api';
import type { ConnectionState } from '@/telemetry/api';
import { getTimeZone } from '@/telemetry/config';
import { createMockSoleStream } from '@/telemetry/mock-sole-stream';
import type { MockScenario } from '@/telemetry/mock-sole-stream';
import type { HeatMap } from '@/telemetry/types';

export function useTelemetry(scenario: MockScenario) {
  const [heatMap, setHeatMap] = useState<HeatMap | null>(null);
  const [connection, setConnection] = useState<ConnectionState>('connecting');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    return connectTelemetry(
      createMockSoleStream(scenario, getTimeZone()),
      setHeatMap,
      (state) => { setConnection(state); if (state === 'connected') setError(null); },
      setError,
    );
  }, [scenario]);

  return { heatMap, connection, error };
}
