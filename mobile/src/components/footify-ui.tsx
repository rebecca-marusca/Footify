import { router } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';

export function ScreenHeader({ eyebrow, title, action }: { eyebrow: string; title: string; action?: string }) {
  return <View style={styles.header}><View><Text style={styles.eyebrow}>{eyebrow}</Text><Text style={styles.title}>{title}</Text></View>{action ? <View style={styles.action}><Text style={styles.actionText}>{action}</Text></View> : null}</View>;
}

export function BalanceRing({ score, size, strokeWidth }: { score: number; size: number; strokeWidth: number }) {
  return <View accessibilityLabel={`Balance score ${score} out of 100`} style={[styles.ring, { width: size, height: size, borderRadius: size / 2, borderWidth: strokeWidth }]}>
    <View style={[styles.ringGap, { width: Math.max(5, (100 - score) * 0.8), height: strokeWidth + 2, top: -strokeWidth, left: size / 2 - strokeWidth - 3 }]} />
    <Text style={[styles.score, { fontSize: size * 0.31 }]}>{score}</Text><Text style={styles.outOf}>/ 100</Text>
  </View>;
}

const pressureColors = ['#2C7F9B', '#38ABC0', '#65CDB1', '#D6D96B', '#F6BD58', '#F27653'];
function PressureSpot({ heel = false }: { heel?: boolean }) {
  const sizes = heel ? [35, 29, 23, 18, 12, 7] : [65, 53, 42, 31, 22, 12];
  return <View style={[styles.spot, heel ? styles.heelSpot : styles.forefootSpot]}>{sizes.map((size, index) =>
    <View key={index} style={{ position: 'absolute', width: size, height: size * (heel ? 1.2 : 0.8), borderRadius: size, backgroundColor: pressureColors[index] }} />
  )}</View>;
}
function Foot({ right = false }: { right?: boolean }) {
  return <View style={[styles.foot, right && styles.rightFoot]}>
    <View style={styles.toes}>{[13, 18, 23, 28, 33].map((height, index) =>
      <View key={index} style={[styles.toe, { height, width: 10 + index * 2, borderRadius: 12 }]}>
        <View style={[styles.toeCenter, { backgroundColor: index === 4 ? '#F3D468' : '#63CBB8' }]} />
      </View>
    )}</View>
    <View style={styles.sole}><PressureSpot /><PressureSpot heel /></View>
  </View>;
}
export function FootMap() {
  return <View style={styles.map} accessibilityLabel="Sample pressure map for left and right feet"><Foot /><Foot right /></View>;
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
  map: { height: 275, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-evenly', marginTop: 3 },
  foot: { width: 100, height: 245, alignItems: 'center' },
  rightFoot: { transform: [{ scaleX: -1 }] },
  toes: { height: 43, width: 94, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-end' },
  toe: { backgroundColor: '#2C7F9B', borderWidth: 1, borderColor: '#6AB5C0', alignItems: 'center', justifyContent: 'center' },
  toeCenter: { width: 5, height: 9, borderRadius: 6 },
  sole: { width: 75, height: 190, marginTop: 4, backgroundColor: '#2C7F9B', borderWidth: 2, borderColor: '#67AEBB', borderTopLeftRadius: 31, borderTopRightRadius: 28, borderBottomLeftRadius: 27, borderBottomRightRadius: 26, transform: [{ rotate: '-7deg' }] },
  spot: { position: 'absolute', alignItems: 'center', justifyContent: 'center' },
  forefootSpot: { top: 13, left: 3, width: 65, height: 56 },
  heelSpot: { bottom: 8, left: 18, width: 35, height: 38 },
  nav: { height: 82, position: 'absolute', bottom: 0, left: 0, right: 0, backgroundColor: '#FFFFFF', borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: '#EDF0ED', flexDirection: 'row', justifyContent: 'space-around', paddingTop: 12, paddingBottom: 14 },
  navItem: { width: 90, alignItems: 'center', gap: 3 },
  navIcon: { color: '#8C9994', fontSize: 23, lineHeight: 23 },
  navText: { color: '#8C9994', fontSize: 11, fontWeight: '600' },
  navActive: { color: '#286C56', fontWeight: '800' },
});
