import { useState, useEffect } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SymbolView } from 'expo-symbols';
import { BalanceRing, FootMap, PressureLegend, ScreenHeader } from '@/components/footify-ui';
import { useTelemetry } from '@/hooks/use-telemetry';
import { useLiveAnalysis } from '@/hooks/use-analysis';
import { LiveAnalysisCard } from '@/components/analysis-card';
import { DemoSetup } from '@/components/demo-setup';
import { AppColors } from '@/constants/app-colors';
import type { BleStatus } from '@/telemetry/ble-source';
const bleStatusLabels: Record<BleStatus, string> = {
  starting: 'Starting',
  scanning: 'Scanning',
  connecting: 'Connecting',
  connected: 'Connected',
  disconnected: 'Offline',
  off: 'Bluetooth off',
  denied: 'Permission denied',
  error: 'Unavailable',
};

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour <= 5) return "Good evening";
  if (hour > 5 && hour < 12) return "Good Morning";
  if (hour < 18) return "Good Afternoon";
  return "Good Evening";
}

export default function HomeScreen() {
  const demo = useTelemetry();
  const { heatMap, error } = demo;
  const isInsoleConnected = demo.bleState === 'connected';
  const analysis = useLiveAnalysis(Boolean(heatMap));
  const activeSensorCount = heatMap?.source?.physicalReadings?.length ?? 0;
  const simulatedSensorCount = Math.max(0, 10 - activeSensorCount);
  const total = (heatMap?.left.totalGrams ?? 0) + (heatMap?.right.totalGrams ?? 0);
  const leftShare = total > 0 ? Math.round((heatMap!.left.totalGrams / total) * 100) : 50;
  const [greeting, setGreeting] = useState(getGreeting());

  useEffect(() => {
    const interval = setInterval(() => {
      setGreeting(getGreeting());
    }, 60_000);
    return () => clearInterval(interval);
  }, []);

  return (
      <ScrollView style={styles.screen} contentContainerStyle={styles.content} contentInsetAdjustmentBehavior="automatic" showsVerticalScrollIndicator={false}>
        <ScreenHeader title={greeting}/>
        <View style={[styles.connection, isInsoleConnected && styles.connectionConnected]}>
          <Text style={styles.connectionText}>Insoles: {bleStatusLabels[demo.bleState]}</Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={!demo.bleEnabled ? 'Connect to insoles' : isInsoleConnected ? 'Disconnect insoles' : 'Stop scanning for insoles'}
            accessibilityState={{ busy: ['starting', 'scanning', 'connecting'].includes(demo.bleState) }}
            onPress={demo.toggleBle}
            style={({ pressed }) => [styles.bluetoothButton, isInsoleConnected && styles.bluetoothButtonConnected, pressed && styles.bluetoothButtonPressed]}
          >
            <SymbolView
              name={{ ios: 'bolt.horizontal', android: 'bolt', web: 'bolt' }}
              size={24}
              tintColor={isInsoleConnected ? AppColors.background : AppColors.text}
            />
          </Pressable>
        </View>
        <View style={styles.mapCard}>
          <View style={styles.cardHeading}><Text style={styles.mapTitle}>Pressure Map</Text></View>
          <FootMap heatMap={heatMap} offline={!heatMap} />
          <PressureLegend />
        </View>
        <View style={styles.scoreCard}>
          {heatMap ? <BalanceRing score={Math.round(heatMap.balanceScore)} size={118} strokeWidth={9} /> : <Text style={styles.waiting}>OFFLINE</Text>}
          <View style={styles.scoreDetails}>
            <Text style={styles.scoreTitle}>Balance Score</Text>
            {heatMap ? <Text style={styles.load}>{leftShare}% L   {100 - leftShare}% R</Text> : <Text style={styles.muted}>Waiting for hardware readings</Text>}
            <Text style={styles.muted}>{heatMap ? `${simulatedSensorCount} simulated · ${activeSensorCount} live sensors` : 'Updates from live insole sensor readings'}</Text>
          </View>
        </View>
        <LiveAnalysisCard
          live={heatMap ? analysis.live : null}
          error={heatMap ? analysis.error : null}
          offline={!heatMap}
        />
        {demo.fresh && error ? <Text style={styles.error}>{error}</Text> : null}
        <DemoSetup settings={demo.settings} apply={demo.applySettings} raw={demo.raw} fresh={demo.fresh} />
      </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: AppColors.background },
  content: { paddingHorizontal: 20, paddingBottom: 32, gap: 18 },
  connection: { minHeight: 64, borderRadius: 17, backgroundColor: AppColors.surface, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingLeft: 16, paddingRight: 8, gap: 10 },
  connectionConnected: { backgroundColor: AppColors.accentSurface },
  connectionText: { color: AppColors.text, fontWeight: '700', fontSize: 15, flex: 1 },
  bluetoothButton: { width: 48, height: 48, borderRadius: 24, backgroundColor: AppColors.surfaceRaised, alignItems: 'center', justifyContent: 'center' },
  bluetoothButtonConnected: { backgroundColor: AppColors.accent },
  bluetoothButtonPressed: { opacity: 0.75 },
  error: { color: AppColors.error, fontSize: 12 },
  mapCard: { backgroundColor: AppColors.mapSurface, padding: 20, borderRadius: 28 },
  cardHeading: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  mapTitle: { color: AppColors.text, fontSize: 20, fontWeight: '800' },
  scoreCard: { flexDirection: 'row', alignItems: 'center', borderRadius: 25, padding: 18, backgroundColor: AppColors.surface, marginBottom: 8 },
  waiting: { width: 118, textAlign: 'center', color: AppColors.muted, fontSize: 20 },
  scoreDetails: { marginLeft: 17, gap: 4, flex: 1 },
  scoreTitle: { color: AppColors.text, fontSize: 20, fontWeight: '800' },
  muted: { color: AppColors.muted, fontSize: 12 },
  load: { color: AppColors.accentSoft, fontSize: 14, fontWeight: '800', marginTop: 2 },
});
