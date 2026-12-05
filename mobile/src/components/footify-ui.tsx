import { Image, StyleSheet, Text, View } from 'react-native';
import { AppColors } from '@/constants/app-colors';

export { FootMap } from './dotted-foot-map';

export function ScreenHeader({ eyebrow, title, action }: { eyebrow: string; title: string; action?: string }) {
  return <View style={styles.header}><View><Text style={styles.eyebrow}>{eyebrow}</Text><Text style={styles.title}>{title}</Text></View>{action ? <View style={styles.action}><Text style={styles.actionText}>{action}</Text></View> : null}</View>;
}

export function BalanceRing({ score, size, strokeWidth }: { score: number; size: number; strokeWidth: number }) {
  return <View accessibilityLabel={`Balance score ${score} out of 100`} style={[styles.ring, { width: size, height: size, borderRadius: size / 2, borderWidth: strokeWidth }]}>
    <View style={[styles.ringGap, { width: Math.max(5, (100 - score) * 0.8), height: strokeWidth + 2, top: -strokeWidth, left: size / 2 - strokeWidth - 3 }]} />
    <Text style={[styles.score, { fontSize: size * 0.31 }]}>{score}</Text><Text style={styles.outOf}>/ 100</Text>
  </View>;
}

export function PressureLegend() {
  return <View style={styles.legend} accessibilityLabel="Pressure scale from low blue to high red">
    <Text style={styles.legendText}>Low</Text>
    <Image source={require('../../assets/images/pressure-legend.png')} style={styles.legendBar} resizeMode="stretch" />
    <Text style={styles.legendText}>High</Text>
  </View>;
};

const styles = StyleSheet.create({
  header: { paddingTop: 15, paddingBottom: 22, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  eyebrow: { color: AppColors.accentSoft, letterSpacing: 1.15, fontSize: 11, fontWeight: '800' },
  title: { marginTop: 5, color: AppColors.text, fontWeight: '800', fontSize: 31, letterSpacing: -0.9 },
  action: { height: 47, width: 47, borderRadius: 24, backgroundColor: AppColors.surfaceRaised, alignItems: 'center', justifyContent: 'center' },
  actionText: { fontSize: 24, color: AppColors.accent },
  ring: { borderColor: AppColors.accent, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  ringGap: { position: 'absolute', backgroundColor: AppColors.surfaceRaised },
  score: { color: AppColors.text, fontWeight: '800', letterSpacing: -1 },
  outOf: { marginTop: -1, color: AppColors.muted, fontSize: 11 },
  legend: { flexDirection: 'row', alignItems: 'center', marginTop: 23, gap: 10 },
  legendText: { color: '#8CA19D', fontSize: 10 },
  legendBar: { height: 6, flex: 1, borderRadius: 99, overflow: 'hidden' },
});
