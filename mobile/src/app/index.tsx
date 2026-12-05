import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { BalanceRing, BottomNavigation, FootMap, ScreenHeader } from '@/components/footify-ui';

export default function HomeScreen() {
  return (
    <SafeAreaView style={styles.screen} edges={['top', 'left', 'right']}>
      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        <ScreenHeader eyebrow="SATURDAY, DECEMBER 5" title="Good morning." action="♧" />
        <View style={styles.connection}><Text style={styles.bluetooth}>ᛒ</Text><Text style={styles.connectionText}>Insoles connected</Text><Text style={styles.battery}>▣ &nbsp;82%</Text></View>
        <View style={styles.mapCard}>
          <View style={styles.cardHeading}><Text style={styles.mapTitle}>Pressure map</Text><View style={styles.live}><Text style={styles.liveText}>● LIVE</Text></View></View>
          <FootMap />
          <View style={styles.statusRow}><View><Text style={styles.footLabel}>LEFT</Text><Text style={[styles.status, styles.balanced]}>Balanced</Text></View><View><Text style={styles.footLabel}>RIGHT</Text><Text style={[styles.status, styles.forefoot]}>Forefoot-heavy</Text></View></View>
          <View style={styles.legend}><Text style={styles.legendText}>Low</Text><View style={styles.gradient} /><Text style={styles.legendText}>High</Text></View>
        </View>
        <View style={styles.scoreCard}><BalanceRing score={96} size={118} strokeWidth={9} /><View style={styles.scoreDetails}><Text style={styles.scoreTitle}>Balance Score</Text><Text style={styles.muted}>Last 10 seconds</Text><Text style={styles.load}>48% L&nbsp;&nbsp; 52% R</Text><Text style={styles.muted}>100 = equal load</Text></View></View>
      </ScrollView>
      <BottomNavigation active="home" />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: '#F4F6F2' }, content: { paddingHorizontal: 20, paddingBottom: 98, gap: 18 },
  connection: { height: 50, borderRadius: 15, backgroundColor: '#E5EFE4', flexDirection: 'row', alignItems: 'center', paddingHorizontal: 16, gap: 10 }, bluetooth: { color: '#2F8768', fontWeight: '800', fontSize: 18 }, connectionText: { color: '#39856B', fontWeight: '700', fontSize: 13 }, battery: { marginLeft: 'auto', color: '#39856B', fontSize: 13, fontWeight: '800' },
  mapCard: { backgroundColor: '#0D2523', padding: 20, borderRadius: 28, minHeight: 445 }, cardHeading: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, mapTitle: { color: '#F7FAF8', fontSize: 20, fontWeight: '800' }, live: { backgroundColor: '#275B42', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 99 }, liveText: { color: '#AEDF94', fontWeight: '800', fontSize: 10, letterSpacing: .6 },
  statusRow: { flexDirection: 'row', justifyContent: 'space-around', marginTop: -2 }, footLabel: { color: '#78908B', textAlign: 'center', fontSize: 9, fontWeight: '800', letterSpacing: 1.1 }, status: { marginTop: 5, fontSize: 13, fontWeight: '700' }, balanced: { color: '#A9D58A' }, forefoot: { color: '#E3B66F' }, legend: { flexDirection: 'row', alignItems: 'center', marginTop: 23, gap: 10 }, legendText: { color: '#8CA19D', fontSize: 10 }, gradient: { height: 6, flex: 1, borderRadius: 99, backgroundColor: '#F8D95C' },
  scoreCard: { flexDirection: 'row', alignItems: 'center', borderRadius: 25, padding: 18, backgroundColor: '#FFFFFF', marginBottom: 8 }, scoreDetails: { marginLeft: 17, gap: 4 }, scoreTitle: { color: '#173531', fontSize: 18, fontWeight: '800' }, muted: { color: '#8A9893', fontSize: 12 }, load: { color: '#36534B', fontSize: 14, fontWeight: '800', marginTop: 2 },
});
