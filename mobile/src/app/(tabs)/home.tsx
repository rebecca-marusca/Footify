import { useState, useEffect, useMemo } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SymbolView } from 'expo-symbols';
import { BalanceRing, FootMap, PressureLegend, ScreenHeader } from '@/components/footify-ui';
import { useTelemetry } from '@/hooks/use-telemetry';
import { useLiveAnalysis } from '@/hooks/use-analysis';
import { LiveAnalysisCard } from '@/components/analysis-card';
import { DemoSetup } from '@/components/demo-setup';
import { AppColors } from '@/constants/app-colors';
import { DEFAULT_MANUAL_LEVELS } from '@/telemetry/demo-core';
import type { SimulationSetup } from '@/telemetry/demo-core';
import type { MockScenario } from '@/telemetry/mock-sole-stream';
import type { FootStatus } from '@/telemetry/types';

const scenarios: MockScenario[] = ['balanced', 'heel heavy', 'forefoot heavy', 'overloaded'];
const manualSimulation: SimulationSetup = { kind: 'manual', levels: DEFAULT_MANUAL_LEVELS };

function statusColor(status?: FootStatus) {
  return status === 'balanced' ? '#A9D58A' : status === 'overloaded' ? AppColors.error : AppColors.accentSoft;
}

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour <= 5) return "Hello";
  if (hour > 5 && hour < 12) return "Good Morning";
  if (hour < 18) return "Good Afternoon";
  return "Good Evening";
}

export default function HomeScreen() {
  const [scenario, setScenario] = useState<MockScenario>('balanced');
  const scenarioSimulation = useMemo<SimulationSetup>(() => ({ kind: 'scenarios', legs: { left: scenario, right: scenario } }), [scenario]);
  const demo = useTelemetry(scenarioSimulation, manualSimulation);
  const { heatMap, connection, error } = demo;
  const analysis = useLiveAnalysis();
  const total = (heatMap?.left.totalGrams ?? 0) + (heatMap?.right.totalGrams ?? 0);
  const leftShare = total > 0 ? Math.round((heatMap!.left.totalGrams / total) * 100) : 50;
  const date = new Intl.DateTimeFormat('en', { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date()).toUpperCase();
  const [greeting, setGreeting] = useState(getGreeting());

  useEffect(() => {
    const interval = setInterval(() => {
      setGreeting(getGreeting());
    }, 60_000);
    return () => clearInterval(interval);
  }, []);

  return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content} contentInsetAdjustmentBehavior="automatic" showsVerticalScrollIndicator={false}>
        <ScreenHeader eyebrow={date} title={greeting}/>
        <View style={styles.connection}>
          <SymbolView name="bolt.horizontal" size={18} tintColor={AppColors.accent} />
          <Text style={styles.connectionText}>Insoles: {connection}</Text>
          <Text style={styles.demoBadge}>LIVE</Text>
        </View>
        <View style={styles.mapCard}>
          <View style={styles.cardHeading}><Text style={styles.mapTitle}>Demo pressure map</Text><View style={styles.live}><Text style={styles.liveText}>{heatMap ? '● DEMO' : 'WAITING'}</Text></View></View>
          <FootMap heatMap={heatMap} />
          <View style={styles.statusRow}>
            <View><Text style={styles.footLabel}>LEFT</Text><Text style={[styles.status, { color: statusColor(heatMap?.left.status) }]}>{heatMap?.left.status ?? '—'}</Text></View>
            <View><Text style={styles.footLabel}>RIGHT</Text><Text style={[styles.status, { color: statusColor(heatMap?.right.status) }]}>{heatMap?.right.status ?? '—'}</Text></View>
          </View>
          <PressureLegend />
        </View>
        <View style={styles.scoreCard}>
          {heatMap ? <BalanceRing score={Math.round(heatMap.balanceScore)} size={118} strokeWidth={9} /> : <Text style={styles.waiting}>— / 100</Text>}
          <View style={styles.scoreDetails}>
            <Text style={styles.scoreTitle}>Demo balance</Text>
            <Text style={styles.muted}>Current connection · simulated</Text>
            {heatMap ? <Text style={styles.load}>{leftShare}% L   {100 - leftShare}% R</Text> : <Text style={styles.muted}>Waiting for readings</Text>}
            <Text style={styles.muted}>100 = equal load over time</Text>
          </View>
        </View>
        <LiveAnalysisCard live={analysis.live} error={analysis.error} />
        <View style={styles.scenarioCard}>
          <Text style={styles.scenarioTitle}>{demo.mode === 'mixed' ? 'Mixed demo: 2 live sensors + 8 simulated' : 'Simulation: all 10 sensors generated'}</Text>
          <Text style={styles.muted}>Balance, foot statuses, and history are simulated results. Values are demo units, not measured grams.</Text>
          <View style={styles.scenarios}>{(['simulation', 'mixed'] as const).map(mode => <Pressable key={mode} accessibilityRole="button" onPress={() => demo.setMode(mode)} style={[styles.scenario, demo.mode === mode && styles.selectedScenario]}><Text style={[styles.scenarioText, demo.mode === mode && styles.selectedScenarioText]}>{mode === 'mixed' ? 'Connect hardware' : 'Full simulation'}</Text></Pressable>)}</View>
          {demo.mode === 'mixed' && <>
            <Text style={styles.scenarioTitle}>Bluetooth: {demo.bleState}</Text>
            <Text style={styles.muted}>{!demo.foreground ? 'Paused while app is in background' : demo.bleMessage ?? (demo.fresh ? 'Receiving physical readings' : 'Waiting for sensor data')}</Text>
            <Text style={styles.muted}>Raw ADC: {demo.fresh ? demo.raw?.rawAdc.join(' / ') : '— / —'}</Text>
            {demo.raw && <Text style={styles.muted}>Device: {demo.raw.deviceId}</Text>}
          </>}
          <Pressable accessibilityRole="button" style={styles.scenario} onPress={() => void demo.exportCapture()}><Text style={styles.scenarioText}>Export raw physical readings ({demo.captureCount})</Text></Pressable>
          {demo.captureError && <Text style={styles.error}>{demo.captureError}</Text>}
        </View>
        {error ? <Text style={styles.error}>{error}</Text> : null}
        {demo.mode === 'mixed' && <DemoSetup settings={demo.settings} apply={demo.applySettings} raw={demo.raw} fresh={demo.fresh} />}
        <View style={styles.scenarioCard}>
          <Text style={styles.scenarioTitle}>Demo scenario</Text>
          <View style={styles.scenarios}>{scenarios.map((option) => <Pressable key={option} onPress={() => setScenario(option)} style={[styles.scenario, scenario === option && styles.selectedScenario]}><Text style={[styles.scenarioText, scenario === option && styles.selectedScenarioText]}>{option}</Text></Pressable>)}</View>
        </View>
      </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: AppColors.background },
  content: { paddingHorizontal: 20, paddingBottom: 32, gap: 18 },
  connection: { height: 50, borderRadius: 15, backgroundColor: AppColors.accentSurface, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, gap: 10 },
  bluetooth: { color: AppColors.accent, fontWeight: '800', fontSize: 18 },
  connectionText: { color: AppColors.accentSoft, fontWeight: '700', fontSize: 13 },
  demoBadge: { marginLeft: 'auto', color: AppColors.accent, fontSize: 10, fontWeight: '800' },
  error: { color: AppColors.error, fontSize: 12 },
  mapCard: { backgroundColor: AppColors.mapSurface, padding: 20, borderRadius: 28 },
  cardHeading: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  mapTitle: { color: AppColors.text, fontSize: 20, fontWeight: '800' },
  live: { backgroundColor: AppColors.accentSurface, paddingHorizontal: 10, paddingVertical: 6, borderRadius: 99 },
  liveText: { color: AppColors.accentSoft, fontWeight: '800', fontSize: 10, letterSpacing: .6 },
  statusRow: { width: '100%', maxWidth: 300, alignSelf: 'center', flexDirection: 'row', justifyContent: 'space-around', marginTop: 2 },
  footLabel: { color: '#78908B', textAlign: 'center', fontSize: 9, fontWeight: '800', letterSpacing: 1.1 },
  status: { marginTop: 5, fontSize: 13, fontWeight: '700', textTransform: 'capitalize' },
  scoreCard: { flexDirection: 'row', alignItems: 'center', borderRadius: 25, padding: 18, backgroundColor: AppColors.surface, marginBottom: 8 },
  waiting: { width: 118, textAlign: 'center', color: AppColors.muted, fontSize: 20 },
  scoreDetails: { marginLeft: 17, gap: 4, flex: 1 },
  scoreTitle: { color: AppColors.text, fontSize: 18, fontWeight: '800' },
  muted: { color: AppColors.muted, fontSize: 12 },
  load: { color: AppColors.accentSoft, fontSize: 14, fontWeight: '800', marginTop: 2 },
  scenarioCard: { backgroundColor: AppColors.surface, borderRadius: 20, padding: 16, gap: 10 },
  scenarioTitle: { color: AppColors.text, fontWeight: '800', fontSize: 14 },
  scenarios: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  scenario: { borderRadius: 12, paddingVertical: 7, paddingHorizontal: 10, backgroundColor: AppColors.surfaceRaised },
  selectedScenario: { backgroundColor: AppColors.accent },
  scenarioText: { color: AppColors.text, textTransform: 'capitalize', fontSize: 12 },
  selectedScenarioText: { color: AppColors.background, fontWeight: '700' },
});
