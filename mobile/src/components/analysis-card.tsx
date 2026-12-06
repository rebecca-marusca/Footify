import { StyleSheet, Text, View } from 'react-native';

import { AppColors } from '@/constants/app-colors';
import type { AnalysisFeatures, AnalysisInsight, AnalysisLive, AnalysisReport } from '@/telemetry/types';

const fmt = (value: number | null | undefined, digits = 0, suffix = '') =>
  value == null || !Number.isFinite(value) ? '—' : `${value.toFixed(digits)}${suffix}`;

function asymmetry(features?: AnalysisFeatures | null) {
  const value = features?.asym_load_pct;
  if (value == null) return '—';
  if (Math.abs(value) < 1) return 'even';
  return `${Math.abs(value).toFixed(0)}% more ${value > 0 ? 'left' : 'right'}`;
}

function Metric({ label, value }: { label: string; value: string }) {
  return <View style={styles.metric}><Text style={styles.metricValue}>{value}</Text><Text style={styles.metricLabel}>{label}</Text></View>;
}

function Metrics({ features }: { features?: AnalysisFeatures | null }) {
  const heel = features?.heel_frac;
  const forefoot = features?.forefoot_frac;
  return <View style={styles.metrics}>
    <Metric label="steps / min" value={fmt(features?.cadence_spm)} />
    <Metric label="stance" value={fmt(features?.stance_time_s, 2, ' s')} />
    <Metric label="load" value={asymmetry(features)} />
    <Metric label="heel / forefoot" value={heel == null ? '—' : `${fmt(heel * 100)} / ${fmt((forefoot ?? 0) * 100)}`} />
  </View>;
}

function HeadlineMessage({ message }: { message: string }) {
  const delimiter = /[.!?](?=\s|$)|:(?=\s|$)/.exec(message);
  const headlineEnd = delimiter ? delimiter.index + 1 : message.length;
  return <Text style={styles.muted}>
    <Text style={styles.messageHeadline}>{message.slice(0, headlineEnd)}</Text>
    {message.slice(headlineEnd)}
  </Text>;
}

function Insight({ insight, emphasizeHeadline = false }: { insight: AnalysisInsight; emphasizeHeadline?: boolean }) {
  const color = insight.severity === 'alert' ? AppColors.error : insight.severity === 'warning' ? AppColors.accentSoft : AppColors.muted;
  return <View style={styles.insight}>
    <Text style={[styles.insightTitle, { color }]}>{insight.title}</Text>
    {emphasizeHeadline ? <HeadlineMessage message={insight.message} /> : <Text style={styles.muted}>{insight.message}</Text>}
  </View>;
}

/** Home screen: what the analysis server says about the recording in progress. */
export function LiveAnalysisCard({ live, error, offline = false }: { live: AnalysisLive | null; error: string | null; offline?: boolean }) {
  const current = live?.window;
  const fatigue = live?.fatigue;
  const alerts = live?.alerts ?? [];
  let status = offline ? 'Offline · waiting for hardware readings' : 'Waiting for the first 10 s of movement…';
  if (!live?.recording) status = 'Not recording';
  else if (live.analysisAvailable === false) status = 'Analysis server offline · heat map still live';
  else if (current) status = `${current.activity} · ${Math.round(current.activity_conf * 100)}% sure`;

  return <View style={styles.card}>
    <View style={styles.heading}><Text style={styles.title}>Gait analysis</Text><Text style={styles.badge}>ALGORITHMIC</Text></View>
    <Text style={styles.status}>{status}</Text>
    {current ? <Metrics features={current.features} /> : null}
    {fatigue?.available ? <Text style={styles.muted}>Fatigue: {fatigue.level ?? '—'} ({fmt(fatigue.index, 2)})</Text> : null}
    {alerts.slice(-2).reverse().map((alert) => <Insight key={alert.id} insight={alert} />)}
    {error ? <Text style={styles.error}>{error}</Text> : null}
    <Text style={styles.footnote}>Updates every 10s of recording. Leave this screen to end the session and get its report in Timeline.</Text>
  </View>;
}

/** Timeline screen: the end-of-session report of the latest recording. */
export function SessionReportCard({ report, error }: { report: AnalysisReport | null; error: string | null }) {
  if (!report) {
    return <View style={styles.card}>
      <Text style={styles.title}>Last session analysis</Text>
      <Text style={styles.muted}>{error ?? 'No finished recording yet. Record on Home, then leave the screen.'}</Text>
    </View>;
  }
  const started = new Date(report.session.started_at);
  const minutes = Math.floor(report.duration_s / 60);
  const seconds = Math.round(report.duration_s % 60);
  const shown = report.insights.filter((insight) => insight.kind !== 'coaching').slice(0, 3);

  return <View style={styles.card}>
    <View style={styles.heading}><Text style={styles.title}>Last session analysis</Text><Text style={styles.badge}>{report.gait?.dominant ?? '—'}</Text></View>
    <Text style={styles.muted}>{started.toLocaleString()} · {minutes > 0 ? `${minutes} min ` : ''}{seconds} s</Text>
    <Metrics features={report.features} />
    {report.fatigue?.available ? <Text style={styles.muted}>Fatigue: {report.fatigue.level ?? '—'} ({fmt(report.fatigue.index, 2)})</Text> : null}
    {report.coaching ? <View style={styles.insight}>
      <Text style={styles.insightTitle}>Coaching</Text>
      {report.coaching.tips.slice(0, 3).map((tip) => <Text key={tip.title} style={styles.muted}>
        • <Text style={styles.messageHeadline}>{tip.title}</Text>: {tip.detail}
      </Text>)}
    </View> : null}
    {shown.map((insight) => <Insight key={insight.id} insight={insight} emphasizeHeadline />)}
    {error ? <Text style={styles.error}>{error}</Text> : null}
    <Text style={styles.footnote}>Automated gait analysis; not a medical assessment.</Text>
  </View>;
}

const styles = StyleSheet.create({
  card: { backgroundColor: AppColors.surface, borderRadius: 22, padding: 18, gap: 10 },
  heading: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  title: { color: AppColors.text, fontSize: 18, fontWeight: '800' },
  badge: { color: AppColors.accent, fontSize: 10, fontWeight: '800', letterSpacing: .6, textTransform: 'uppercase' },
  status: { color: AppColors.accentSoft, fontSize: 14, fontWeight: '700', textTransform: 'capitalize' },
  metrics: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  metric: { flexGrow: 1, flexBasis: '45%', backgroundColor: AppColors.surfaceRaised, borderRadius: 14, padding: 10 },
  metricValue: { color: AppColors.text, fontSize: 16, fontWeight: '800' },
  metricLabel: { color: AppColors.subtle, fontSize: 11, marginTop: 2 },
  insight: { backgroundColor: AppColors.surfaceRaised, borderRadius: 14, padding: 10, gap: 4 },
  insightTitle: { color: AppColors.text, fontSize: 13, fontWeight: '800' },
  messageHeadline: { color: AppColors.text, fontWeight: '800' },
  muted: { color: AppColors.muted, fontSize: 12, lineHeight: 17 },
  error: { color: AppColors.error, fontSize: 12 },
  footnote: { color: AppColors.subtle, fontSize: 11 },
});
