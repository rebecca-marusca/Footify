import { useEffect, useState } from 'react';

import { getStatistics } from '@/telemetry/api';
import type { Period, Statistics } from '@/telemetry/types';

const PERIODS: Period[] = ['day', 'week', 'month'];

export function useStatistics() {
  const [statistics, setStatistics] = useState<Partial<Record<Period, Statistics>>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const results = await Promise.all(PERIODS.map((period) => getStatistics(period)));
        if (active) {
          setStatistics(Object.fromEntries(results.map((result) => [result.period, result])));
          setError(null);
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : 'Unable to load statistics.');
      }
    };
    void refresh();
    const timer = setInterval(() => void refresh(), 15000);
    return () => { active = false; clearInterval(timer); };
  }, []);

  return { statistics, error };
}
