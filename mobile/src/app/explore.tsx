import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { BalanceRing, BottomNavigation, ScreenHeader } from '@/components/footify-ui';
import { useStatistics } from '@/hooks/use-statistics';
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

  return <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
    <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
      <ScreenHeader eyebrow="SIMULATED RESULTS · NOT REAL MEASUREMENTS" title="Demo history" />
      <Text style={styles.overview}>Mixed and fully simulated recordings only. History is kept in memory and resets when the backend restarts. New readings appear after the next 60-second save.</Text>
      {error ? <Text style={styles.error}>{error}</Text> : null}
      <View style={styles.balanceCard}>
        {weekly?.avgBalanceScore != null ? <BalanceRing score={Math.round(weekly.avgBalanceScore)} size={145} strokeWidth={9} /> : <Text style={styles.waiting}>— / 100</Text>}
        <View style={styles.summary}><Text style={styles.summaryTitle}>Weekly average</Text><Text style={styles.trend}>{trend(weekly)}</Text><Text style={styles.samples}>{weekly?.sampleCount ?? 0} paired samples</Text></View>
      </View>
      {periods.map(({ key, label }) => {
        const stat = statistics[key];
        return <View key={key} style={styles.periodCard}>
          <View style={styles.periodTop}><Text style={styles.periodTitle}>{label}</Text><Text style={styles.periodScore}>{stat?.avgBalanceScore == null ? '—' : `${Math.round(stat.avgBalanceScore)} / 100`}</Text></View>
          <Text style={styles.trend}>{trend(stat)}</Text>
          <Text style={styles.overview}>{stat?.overview ?? 'Loading statistics…'}</Text>
        </View>;
      })}
    </ScrollView>
    <BottomNavigation active="timeline" />
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: '#F4F6F2' },
  content: { paddingHorizontal: 20, paddingBottom: 110, gap: 18 },
  error: { color: '#B44837', fontSize: 12 },
  balanceCard: { backgroundColor: '#FFFFFF', borderRadius: 27, padding: 25, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around', minHeight: 195 },
  waiting: { width: 145, textAlign: 'center', color: '#8A9893', fontSize: 20 },
  summary: { flex: 1, marginLeft: 18, gap: 6 },
  summaryTitle: { color: '#193A34', fontSize: 18, fontWeight: '800' },
  trend: { color: '#398B6A', fontSize: 13, fontWeight: '700' },
  samples: { color: '#8A9893', fontSize: 11 },
  periodCard: { backgroundColor: '#FFFFFF', borderRadius: 22, padding: 20, gap: 8 },
  periodTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  periodTitle: { color: '#29453F', fontSize: 16, fontWeight: '800' },
  periodScore: { color: '#287C5C', fontSize: 20, fontWeight: '800' },
  overview: { color: '#60736B', fontSize: 12, lineHeight: 18 },
});
