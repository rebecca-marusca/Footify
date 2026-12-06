import { useEffect, useState } from 'react';

import { getAnalysisSessions, getLiveAnalysis, getSessionReport } from '@/telemetry/api';
import type { AnalysisLive, AnalysisReport } from '@/telemetry/types';

/** Polls the backend's in-memory view of the current recording (never reaches the analysis server). */
export function useLiveAnalysis(enabled = true, intervalMs = 3000) {
  const [live, setLive] = useState<AnalysisLive | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!enabled) return;

    let active = true;
    const refresh = async () => {
      try {
        const value = await getLiveAnalysis();
        if (active) { setLive(value); setError(null); }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : 'Unable to load analysis.');
      }
    };
    void refresh();
    const timer = setInterval(() => void refresh(), intervalMs);
    return () => { active = false; clearInterval(timer); };
  }, [enabled, intervalMs]);

  return { live: enabled ? live : null, error: enabled ? error : null };
}

/** Report of the most recent finished recording. Finished reports are cached by the backend. */
export function useLatestReport(intervalMs = 15000) {
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let shownId: string | null = null;
    const refresh = async () => {
      try {
        const latest = (await getAnalysisSessions(5)).find((session) => session.status === 'ended');
        if (!latest) { if (active) setError(null); return; }
        if (latest.id !== shownId) {
          const value = await getSessionReport(latest.id);
          if (!active) return;
          shownId = latest.id;
          setReport(value);
        }
        if (active) setError(null);
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : 'Unable to load the session report.');
      }
    };
    void refresh();
    const timer = setInterval(() => void refresh(), intervalMs);
    return () => { active = false; clearInterval(timer); };
  }, [intervalMs]);

  return { report, error };
}
