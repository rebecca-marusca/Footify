import type { Period, Statistics } from './types';

export type TimelineSummary = Pick<Statistics, 'period' | 'avgBalanceScore' | 'improvementToLast' | 'overview' | 'sampleCount'>;
export type TimelineBar = { label: string; score: number | null };
export type DemoReading = { id: string; time: string; duration: string; score: number };

type PeriodTotals = { leftImpulse: number; rightImpulse: number; sampleCount: number };

// Matches the backend's minimumComparisonSamples and pressure-time balance formula.
const MINIMUM_COMPARISON_SAMPLES = 30;

function balanceScore(totals: PeriodTotals): number | null {
  const total = totals.leftImpulse + totals.rightImpulse;
  if (totals.sampleCount === 0 || total <= 0) return null;
  return 100 * (1 - Math.abs(totals.leftImpulse - totals.rightImpulse) / total);
}

function demoSummary(period: Period, current: PeriodTotals, previous: PeriodTotals): TimelineSummary {
  const score = balanceScore(current);
  const previousScore = balanceScore(previous);
  const improvement = current.sampleCount >= MINIMUM_COMPARISON_SAMPLES
    && previous.sampleCount >= MINIMUM_COMPARISON_SAMPLES
    && score !== null && previousScore !== null
    ? score - previousScore : null;
  const overview = score === null
    ? `No usable pressure data is available for this ${period}.`
    : improvement === null
      ? `Balance score was ${Math.round(score)}% from ${current.sampleCount} paired samples; no usable previous-period comparison is available.`
      : `Balance score was ${Math.round(score)}%, ${improvement >= 0 ? 'up' : 'down'} ${Math.round(Math.abs(improvement))} points from the previous period.`;

  return { period, avgBalanceScore: score, improvementToLast: improvement, overview, sampleCount: current.sampleCount };
}

// Illustrative pressure-time integrals: week = 93 vs 88, month = 91 vs 87.
// Sample counts represent roughly 18 and 88 minutes respectively at 10 Hz.
export const demoTimeline = {
  week: demoSummary('week',
    { leftImpulse: 9_300_000, rightImpulse: 10_700_000, sampleCount: 10_800 },
    { leftImpulse: 8_800_000, rightImpulse: 11_200_000, sampleCount: 9_600 }),
  month: demoSummary('month',
    { leftImpulse: 45_500_000, rightImpulse: 54_500_000, sampleCount: 52_800 },
    { leftImpulse: 43_500_000, rightImpulse: 56_500_000, sampleCount: 48_000 }),
  bars: {
    week: [
      { label: 'M', score: 88 },
      { label: 'T', score: 91 },
      { label: 'W', score: 92 },
      { label: 'T', score: 94 },
      { label: 'F', score: 94 },
      { label: 'S', score: 99 },
      { label: 'S', score: null },
    ] satisfies TimelineBar[],
    month: [
      { label: 'W1', score: 89 },
      { label: 'W2', score: 90 },
      { label: 'W3', score: 91 },
      { label: 'W4', score: 93 },
      { label: 'W5', score: 92 },
    ] satisfies TimelineBar[],
  },
  recentReadings: [
    { id: 'sample-reading-1', time: 'Today, 9:41 AM', duration: '10-second window', score: 96 },
    { id: 'sample-reading-2', time: 'Today, 9:40 AM', duration: '10-second window', score: 90 },
  ] satisfies DemoReading[],
} as const;
