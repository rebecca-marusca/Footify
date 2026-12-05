import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SymbolView } from 'expo-symbols';

import { SessionReportCard } from '@/components/analysis-card';
import { BalanceRing, ScreenHeader } from '@/components/footify-ui';
import { AppColors } from '@/constants/app-colors';
import { useLatestReport } from '@/hooks/use-analysis';
import { useStatistics } from '@/hooks/use-statistics';
import { demoTimeline } from '@/telemetry/demo-timeline';
import type { TimelineSummary } from '@/telemetry/demo-timeline';
import type { Statistics } from '@/telemetry/types';

type TimelinePeriod = 'week' | 'month';

const periodOptions: { key: TimelinePeriod; label: string }[] = [
  { key: 'week', label: 'This week' },
  { key: 'month', label: 'This month' },
];

function withDemoSeed(stat: Statistics | undefined, seed: TimelineSummary): TimelineSummary {
  return stat && stat.sampleCount > 0 ? stat : seed;
}

function dateRangeLabel(period: TimelinePeriod) {
  const today = new Date();
  let start: Date;
  let end: Date;

  if (period === 'week') {
    const mondayOffset = (today.getDay() + 6) % 7;
    start = new Date(today.getFullYear(), today.getMonth(), today.getDate() - mondayOffset);
    end = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 6);
  } else {
    start = new Date(today.getFullYear(), today.getMonth(), 1);
    end = new Date(today.getFullYear(), today.getMonth() + 1, 0);
  }

  const startLabel = new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    ...(start.getFullYear() !== end.getFullYear() ? { year: 'numeric' as const } : {}),
  }).format(start);
  const endLabel = new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(end);

  return `${startLabel} – ${endLabel}`;
}

function Comparison({ label, delta }: { label: string; delta: number | null }) {
  const rounded = delta == null ? null : Math.round(delta);
  const color = rounded == null ? AppColors.muted : rounded >= 0 ? AppColors.accent : AppColors.error;
  const value = rounded == null ? '—' : `${rounded > 0 ? '+' : ''}${rounded} pts`;

  return <View style={styles.comparison}>
    <Text style={[styles.comparisonValue, { color }]}>{value}</Text>
    <Text style={styles.comparisonLabel}>{label}</Text>
  </View>;
}

function SampleBadge() {
  return <View style={styles.sampleBadge}><Text style={styles.sampleBadgeText}>SAMPLE</Text></View>;
}

export default function TimelineScreen() {
  const { statistics, error } = useStatistics();
  const latest = useLatestReport();
  const [period, setPeriod] = useState<TimelinePeriod>('week');
  const [periodMenuOpen, setPeriodMenuOpen] = useState(false);

  const weekly = withDemoSeed(statistics.week, demoTimeline.week);
  const monthly = withDemoSeed(statistics.month, demoTimeline.month);
  const selected = period === 'week' ? weekly : monthly;
  const preview = period === 'week' ? !statistics.week?.sampleCount : !statistics.month?.sampleCount;
  const bars = demoTimeline.bars[period];
  const lastBarIndex = bars.reduce((last, bar, index) => bar.score == null ? last : index, -1);

  return <ScrollView
    style={styles.screen}
    contentContainerStyle={styles.content}
    contentInsetAdjustmentBehavior="automatic"
    showsVerticalScrollIndicator={false}
  >
    <ScreenHeader title="Timeline" />
    {error && <Text style={styles.error}>Statistics could not refresh. Available values may be out of date.</Text>}

    <View style={styles.periodCard}>
      <View style={styles.periodPickerContainer}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={`Choose timeline period, currently ${periodOptions.find((option) => option.key === period)?.label}`}
          accessibilityState={{ expanded: periodMenuOpen }}
          onPress={() => setPeriodMenuOpen((open) => !open)}
          style={({ pressed }) => [styles.periodPicker, pressed && styles.pressed]}
        >
          <Text style={styles.periodPickerLabel}>{periodOptions.find((option) => option.key === period)?.label}</Text>
          <SymbolView
            name={{ ios: 'chevron.down', android: 'expand_more', web: 'expand_more' }}
            size={16}
            tintColor={AppColors.accentSoft}
          />
        </Pressable>
        <Text style={styles.periodRange}>{dateRangeLabel(period)}</Text>
        {periodMenuOpen && <View style={styles.periodMenu}>
          {periodOptions.map((option) => <Pressable
            key={option.key}
            accessibilityRole="button"
            accessibilityState={{ selected: period === option.key }}
            onPress={() => {
              setPeriod(option.key);
              setPeriodMenuOpen(false);
            }}
            style={({ pressed }) => [styles.periodOption, pressed && styles.pressed]}
          >
            <Text style={[styles.periodOptionLabel, period === option.key && styles.periodOptionSelected]}>{option.label}</Text>
          </Pressable>)}
        </View>}
      </View>
    </View>

    <View style={styles.balanceCard}>
      <View style={styles.sectionHeading}>
        <Text style={styles.sectionTitle}>Balance Score</Text>
        {preview && <SampleBadge />}
      </View>
      <View style={styles.scoreLayout}>
        {selected.avgBalanceScore != null
          ? <BalanceRing score={Math.round(selected.avgBalanceScore)} size={138} strokeWidth={10} />
          : <Text style={styles.waiting}>— / 100</Text>}
        <View style={styles.comparisonList}>
          <Comparison label="vs last week" delta={weekly.improvementToLast} />
          <Comparison label="vs last month" delta={monthly.improvementToLast} />
        </View>
      </View>
      <Text style={styles.samples}>{selected.sampleCount.toLocaleString()} paired samples</Text>
    </View>

    <View style={styles.chartCard}>
      <View style={styles.sectionHeading}>
        <Text style={styles.sectionTitle}>{period === 'week' ? 'Daily Balance Score' : 'Weekly Balance Score'}</Text>
        <SampleBadge />
      </View>
      <View style={styles.chartRow}>
        {bars.map((bar, index) => <View key={`${bar.label}-${index}`} style={styles.barGroup}>
          <Text style={styles.barValue}>{bar.score == null ? '—' : bar.score}</Text>
          <View style={styles.barTrack}>
            <View style={[
              styles.barFill,
              {
                height: bar.score == null ? 4 : Math.round((104 * bar.score) / 100),
                backgroundColor: index === lastBarIndex ? AppColors.accent : AppColors.accentStrong,
              },
            ]} />
          </View>
          <Text style={styles.barLabel}>{bar.label}</Text>
        </View>)}
      </View>
      <Text style={styles.chartNote}>Illustrative sample scores; daily history is not available from the server yet.</Text>
    </View>

    <View style={styles.readingsCard}>
      <View style={styles.sectionHeading}>
        <Text style={styles.sectionTitle}>Recent readings</Text>
        <SampleBadge />
      </View>
      {demoTimeline.recentReadings.map((reading, index) => <View
        key={reading.id}
        style={[styles.readingRow, index === demoTimeline.recentReadings.length - 1 && styles.readingRowLast]}
      >
        <View style={styles.readingIcon}>
          <SymbolView
            name={{ ios: 'clock', android: 'schedule', web: 'schedule' }}
            size={18}
            tintColor={AppColors.accent}
          />
        </View>
        <View style={styles.readingDescription}>
          <Text style={styles.readingTime}>{reading.time}</Text>
          <Text style={styles.readingDuration}>{reading.duration}</Text>
        </View>
        <Text style={styles.readingScore}>{reading.score}</Text>
        <Text style={styles.readingOutOf}>/ 100</Text>
      </View>)}
      <Text style={styles.chartNote}>These sample readings are illustrative, not recorded measurements.</Text>
    </View>

    <SessionReportCard report={latest.report} error={latest.error} />
  </ScrollView>;
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: AppColors.background },
  content: { paddingHorizontal: 20, paddingBottom: 32, gap: 16 },
  error: { color: AppColors.error, fontSize: 12 },
  pressed: { opacity: 0.72 },
  periodCard: { backgroundColor: AppColors.surface, borderRadius: 20, paddingHorizontal: 16, paddingVertical: 14 },
  periodPickerContainer: { alignItems: 'flex-start' },
  periodPicker: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: 6, paddingVertical: 2 },
  periodPickerLabel: { color: AppColors.text, fontSize: 16, fontWeight: '800', textTransform: 'capitalize' },
  periodRange: { color: AppColors.muted, fontSize: 12, marginTop: 5 },
  periodMenu: {
    marginTop: 8,
    minWidth: 150,
    alignSelf: 'flex-start',
    backgroundColor: AppColors.surfaceRaised,
    borderRadius: 14,
    padding: 5,
  },
  periodOption: { paddingHorizontal: 12, paddingVertical: 10, borderRadius: 10 },
  periodOptionLabel: { color: AppColors.text, fontSize: 14 },
  periodOptionSelected: { color: AppColors.accent, fontWeight: '800' },
  balanceCard: { backgroundColor: AppColors.surface, borderRadius: 24, padding: 18, gap: 14 },
  sectionHeading: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  sectionTitle: { color: AppColors.text, fontSize: 16, fontWeight: '800' },
  sampleBadge: { backgroundColor: AppColors.accentSurface, borderRadius: 99, paddingHorizontal: 8, paddingVertical: 4 },
  sampleBadgeText: { color: AppColors.accentSoft, fontSize: 9, fontWeight: '800', letterSpacing: 0.5 },
  scoreLayout: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around', gap: 12 },
  waiting: { width: 138, textAlign: 'center', color: AppColors.muted, fontSize: 20 },
  comparisonList: { flex: 1, gap: 14, paddingLeft: 8 },
  comparison: { gap: 2 },
  comparisonValue: { fontSize: 21, fontWeight: '800' },
  comparisonLabel: { color: AppColors.muted, fontSize: 11 },
  samples: { color: AppColors.muted, fontSize: 11, textAlign: 'center' },
  chartCard: { backgroundColor: AppColors.surface, borderRadius: 22, padding: 18, gap: 16 },
  chartRow: { flexDirection: 'row', justifyContent: 'space-between', gap: 4 },
  barGroup: { flex: 1, alignItems: 'center', gap: 7 },
  barValue: { color: AppColors.muted, fontSize: 10, height: 14, textAlign: 'center' },
  barTrack: { width: 22, height: 104, justifyContent: 'flex-end', overflow: 'hidden', backgroundColor: AppColors.surfaceRaised, borderRadius: 8 },
  barFill: { width: '100%', borderRadius: 8 },
  barLabel: { color: AppColors.muted, fontSize: 10 },
  chartNote: { color: AppColors.subtle, fontSize: 10, lineHeight: 15 },
  readingsCard: { backgroundColor: AppColors.surface, borderRadius: 22, padding: 18, gap: 6 },
  readingRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: AppColors.border, gap: 10 },
  readingRowLast: { borderBottomWidth: 0 },
  readingIcon: { width: 36, height: 36, borderRadius: 12, alignItems: 'center', justifyContent: 'center', backgroundColor: AppColors.accentSurface },
  readingDescription: { flex: 1, gap: 2 },
  readingTime: { color: AppColors.text, fontSize: 13, fontWeight: '700' },
  readingDuration: { color: AppColors.muted, fontSize: 10 },
  readingScore: { color: AppColors.accent, fontSize: 18, fontWeight: '800' },
  readingOutOf: { color: AppColors.muted, fontSize: 10 },
});
