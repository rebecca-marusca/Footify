import { router } from 'expo-router';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';
import type { ContactLevel, HeatMap, SensorId } from '@/telemetry/types';

export function ScreenHeader({ eyebrow, title, action }: { eyebrow: string; title: string; action?: string }) {
  return <View style={styles.header}><View><Text style={styles.eyebrow}>{eyebrow}</Text><Text style={styles.title}>{title}</Text></View>{action ? <View style={styles.action}><Text style={styles.actionText}>{action}</Text></View> : null}</View>;
}

export function BalanceRing({ score, size, strokeWidth }: { score: number; size: number; strokeWidth: number }) {
  return <View accessibilityLabel={`Balance score ${score} out of 100`} style={[styles.ring, { width: size, height: size, borderRadius: size / 2, borderWidth: strokeWidth }]}>
    <View style={[styles.ringGap, { width: Math.max(5, (100 - score) * 0.8), height: strokeWidth + 2, top: -strokeWidth, left: size / 2 - strokeWidth - 3 }]} />
    <Text style={[styles.score, { fontSize: size * 0.31 }]}>{score}</Text><Text style={styles.outOf}>/ 100</Text>
  </View>;
}

// Positions are measured in the exported 314 × 242 Figma frame.
const sensorPositions: Record<SensorId, { x: number; y: number }> = {
  heel: { x: 86, y: 198 },
  midfoot_medial: { x: 76, y: 139 },
  midfoot_lateral: { x: 111, y: 131 },
  forefoot_medial: { x: 83, y: 90 },
  forefoot_lateral: { x: 104, y: 87 },
};
const markerColors: Record<ContactLevel, string> = {
  none: '#2C7F9B', low: '#65CDB1', medium: '#F6D76B', high: '#F27653',
};

export function FootMap({ heatMap }: { heatMap?: HeatMap | null }) {
  return <View style={styles.map} accessibilityLabel="Figma foot heatmap illustration with live sensor markers">
    <Image source={require('../../assets/images/figma-foot-heatmaps.png')} style={styles.mapImage} resizeMode="contain" />
    {heatMap && (['left', 'right'] as const).flatMap((side) => heatMap[side].sensors.map((sensor) => {
      const position = sensorPositions[sensor.sensorId as SensorId];
      if (!position) return null;
      const x = side === 'left' ? position.x : 314 - position.x;
      return <View key={`${side}-${sensor.sensorId}`}
        accessibilityLabel={`${side} ${sensor.sensorId}: ${sensor.contact}, ${Math.round(sensor.grams)} demo units`}
        style={[styles.sensorMarker, { left: `${(x / 314) * 100}%`, top: `${(position.y / 242) * 100}%`, backgroundColor: markerColors[sensor.contact] }]} />;
    }))}
  </View>;
}

export function BottomNavigation({ active }: { active: 'home' | 'timeline' | 'profile' }) {
  const tabs = [
    { key: 'home', label: 'Home', icon: '⌂', path: '/' },
    { key: 'timeline', label: 'Timeline', icon: '⌁', path: '/explore' },
    { key: 'profile', label: 'Profile', icon: '♙', path: '/profile' },
  ] as const;
  return <View style={styles.nav}>{tabs.map(tab => {
    const selected = tab.key === active;
    return <Pressable key={tab.key} accessibilityRole="tab" accessibilityState={{ selected }} onPress={() => !selected && router.replace(tab.path as never)} style={styles.navItem}>
      <Text style={[styles.navIcon, selected && styles.navActive]}>{tab.icon}</Text><Text style={[styles.navText, selected && styles.navActive]}>{tab.label}</Text>
    </Pressable>;
  })}</View>;
}

const styles = StyleSheet.create({
  header: { paddingTop: 15, paddingBottom: 22, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  eyebrow: { color: '#83928C', letterSpacing: 1.15, fontSize: 11, fontWeight: '800' },
  title: { marginTop: 5, color: '#193A34', fontWeight: '800', fontSize: 31, letterSpacing: -0.9 },
  action: { height: 47, width: 47, borderRadius: 24, backgroundColor: '#FFFFFF', alignItems: 'center', justifyContent: 'center' },
  actionText: { fontSize: 24, color: '#193A34' },
  ring: { borderColor: '#328866', alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  ringGap: { position: 'absolute', backgroundColor: '#E6EEE7' },
  score: { color: '#193A34', fontWeight: '800', letterSpacing: -1 },
  outOf: { marginTop: -1, color: '#8A9893', fontSize: 11 },
  map: { width: '100%', aspectRatio: 314 / 242, alignSelf: 'center', marginTop: 12 },
  mapImage: { width: '100%', height: '100%' },
  sensorMarker: { position: 'absolute', width: 9, height: 9, borderRadius: 5, borderWidth: 1.5, borderColor: '#F4FAF4', marginLeft: -4.5, marginTop: -4.5 },
  nav: { height: 82, position: 'absolute', bottom: 0, left: 0, right: 0, backgroundColor: '#FFFFFF', borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#EDF0ED', flexDirection: 'row', justifyContent: 'space-around', paddingTop: 12, paddingBottom: 14 },
  navItem: { width: 90, alignItems: 'center', gap: 3 },
  navIcon: { color: '#8C9994', fontSize: 23, lineHeight: 23 },
  navText: { color: '#8C9994', fontSize: 11, fontWeight: '600' },
  navActive: { color: '#286C56', fontWeight: '800' },
});
