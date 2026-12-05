import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { BalanceRing, ScreenHeader } from '@/components/footify-ui';
import { useStatistics } from '@/hooks/use-statistics';
import { useLatestReport } from '@/hooks/use-analysis';
import { SessionReportCard } from '@/components/analysis-card';
import { AppColors } from '@/constants/app-colors';
import type { Period, Statistics } from '@/telemetry/types';

const periods: { key: Period; label: string }[] = [
  { key: 'day', label: 'Today' },
  { key: 'week', label: 'This week' },
  { key: 'month', label: 'This month' },
];

function trend(stat?: Statistics) {
  const delta = stat?.improvementToLast;
  if (delta == null) return 'No comparison yet';
  return `${delta >= 0 ? '+' : ''}${Math.round(delta)} points vs prior ${stat!.period}`;
}

export default function TimelineScreen() {
  const { statistics, error } = useStatistics();
  const weekly = statistics.week;
  const latest = useLatestReport();

  return <ScrollView style={styles.screen} contentContainerStyle={styles.content} contentInsetAdjustmentBehavior="automatic" showsVerticalScrollIndicator={false}>
      <ScreenHeader eyebrow="SIMULATED RESULTS · NOT REAL MEASUREMENTS" title="Demo history" />
      <Text style={styles.overview}>Mixed and fully simulated recordings only. History is kept in memory and resets when the backend restarts. New readings appear after the next 60-second save.</Text>
      {error ? <Text style={styles.error}>{error}</Text> : null}
      <View style={styles.balanceCard}>
        {weekly?.avgBalanceScore != null ? <BalanceRing score={Math.round(weekly.avgBalanceScore)} size={145} strokeWidth={9} /> : <Text style={styles.waiting}>— / 100</Text>}
        <View style={styles.summary}><Text style={styles.summaryTitle}>Weekly average</Text><Text style={styles.trend}>{trend(weekly)}</Text><Text style={styles.samples}>{weekly?.sampleCount ?? 0} paired samples</Text></View>
      </View>
      <SessionReportCard report={latest.report} error={latest.error} />
      {periods.map(({ key, label }) => {
        const stat = statistics[key];
        return <View key={key} style={styles.periodCard}>
          <View style={styles.periodTop}><Text style={styles.periodTitle}>{label}</Text><Text style={styles.periodScore}>{stat?.avgBalanceScore == null ? '—' : `${Math.round(stat.avgBalanceScore)} / 100`}</Text></View>
          <Text style={styles.trend}>{trend(stat)}</Text>
          <Text style={styles.overview}>{stat?.overview ?? 'Loading statistics…'}</Text>
        </View>;
      })}
    </ScrollView>;
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: AppColors.background },
  content: { paddingHorizontal: 20, paddingBottom: 32, gap: 18 },
  error: { color: AppColors.error, fontSize: 12 },
  balanceCard: { backgroundColor: AppColors.surface, borderRadius: 27, padding: 25, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around', minHeight: 195 },
  waiting: { width: 145, textAlign: 'center', color: AppColors.muted, fontSize: 20 },
  summary: { flex: 1, marginLeft: 18, gap: 6 },
  summaryTitle: { color: AppColors.text, fontSize: 18, fontWeight: '800' },
  trend: { color: AppColors.accentSoft, fontSize: 13, fontWeight: '700' },
  samples: { color: AppColors.muted, fontSize: 11 },
  periodCard: { backgroundColor: AppColors.surface, borderRadius: 22, padding: 20, gap: 8 },
  periodTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  periodTitle: { color: AppColors.text, fontSize: 16, fontWeight: '800' },
  periodScore: { color: AppColors.accent, fontSize: 20, fontWeight: '800' },
  overview: { color: AppColors.muted, fontSize: 12, lineHeight: 18 },
});
