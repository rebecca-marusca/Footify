import { Image, StyleSheet, Text, useWindowDimensions, View } from 'react-native';

import { footDots } from './foot-dots';
import { AppColors } from '@/constants/app-colors';
import type { ContactLevel, FootHeatMap, FootSide, FootStatus, HeatMap, SensorId } from '@/telemetry/types';

type Point = { x: number; y: number };
type DotSample = Point & { weights: { sensorId: SensorId; weight: number }[] };

const sensorPositions: Record<SensorId, Point> = {
  forefoot_medial: { x: 81, y: 89 },
  forefoot_lateral: { x: 45, y: 98 },
  midfoot_medial: { x: 66, y: 148 },
  midfoot_lateral: { x: 41, y: 148 },
  heel: { x: 62, y: 218 },
};
const sensorOrder: SensorId[] = ['forefoot_medial', 'forefoot_lateral', 'midfoot_medial', 'midfoot_lateral', 'heel'];
const palette = [
  [63, 135, 205], [41, 188, 198], [55, 199, 139],
  [199, 250, 49], [255, 211, 74], [255, 140, 58], [239, 70, 69],
] as const;

function sensorPoint(side: FootSide, sensorId: SensorId): Point {
  const point = sensorPositions[sensorId];
  return { x: side === 'left' ? point.x : 120 - point.x, y: point.y };
}

function makeDotSamples(side: FootSide): DotSample[] {
  return footDots[side].map(([x, y]) => {
    const influences = sensorOrder.map((sensorId) => {
      const point = sensorPoint(side, sensorId);
      const distanceSquared = (x - point.x) ** 2 + (y - point.y) ** 2;
      return { sensorId, weight: 1 / (distanceSquared + 64) };
    });
    const total = influences.reduce((sum, influence) => sum + influence.weight, 0);
    return { x, y, weights: influences.map(({ sensorId, weight }) => ({ sensorId, weight: weight / total })) };
  });
}

const dots: Record<FootSide, DotSample[]> = {
  left: makeDotSamples('left'),
  right: makeDotSamples('right'),
};
const statusSpacing = 12;
const statusLineHeight = 16;

function statusColor(status?: FootStatus) {
  return status === 'balanced' ? '#A9D58A' : status === 'overloaded' ? AppColors.error : AppColors.accentSoft;
}

function pressureValue(contact: ContactLevel, grams: number) {
  if (contact === 'none') return 0;
  const base = { low: 0.22, medium: 0.58, high: 0.88 }[contact];
  return Math.min(1, base + Math.min(1, Math.max(0, grams / 5000)) * 0.1);
}

function pressureColor(value: number) {
  if (value === 0) return AppColors.text;
  const position = Math.min(1, Math.max(0, value)) * (palette.length - 1);
  const index = Math.min(Math.floor(position), palette.length - 2);
  const blend = position - index;
  const rgb = palette[index].map((channel, i) => Math.round(channel + (palette[index + 1][i] - channel) * blend));
  return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`;
}

function withAlpha(color: string, alpha: number) {
  return color.replace('rgb(', 'rgba(').replace(')', `, ${alpha})`);
}

function Foot({ side, data, width, offline }: {
  side: FootSide;
  data?: FootHeatMap;
  width: number;
  offline: boolean;
}) {
  const scale = width / 120;
  const height = 250 * scale;
  const source = side === 'left' ? require('../../assets/images/foot-left.png') : require('../../assets/images/foot-right.png');
  const values = {} as Record<SensorId, number>;
  for (const sensorId of sensorOrder) {
    const reading = data?.sensors.find((sensor) => sensor.sensorId === sensorId);
    values[sensorId] = pressureValue(reading?.contact ?? 'none', reading?.grams ?? 0);
  }

  return <View style={{ width, height, opacity: offline ? 0.35 : 1 }} accessible accessibilityLabel={`${side} foot pressure map`}>
    <Image source={source} resizeMode="stretch" style={[styles.footprint, { width, height }]} />
    {dots[side].map((dot, index) => {
      const value = dot.weights.reduce((sum, influence) => sum + values[influence.sensorId] * influence.weight, 0);
      const color = pressureColor(value);
      const diameter = 5.5 * scale;
      return <View key={index} style={[styles.smallDot, {
        left: (dot.x - 2.75) * scale, top: (dot.y - 2.75) * scale,
        width: diameter, height: diameter, borderRadius: diameter / 2,
        backgroundColor: color, opacity: value === 0 ? 0.3 : 0.55 + value * 0.45,
        boxShadow: value > 0 ? `0px 0px ${8 * scale}px ${withAlpha(color, 0.6)}` : undefined,
      }]} />;
    })}
    {sensorOrder.map((sensorId) => {
      const point = sensorPoint(side, sensorId);
      const color = pressureColor(values[sensorId]);
      const diameter = 22 * scale;
      return <View key={sensorId} style={[styles.sensorDot, {
        left: (point.x - 11) * scale, top: (point.y - 11) * scale,
        width: diameter, height: diameter, borderRadius: diameter / 2,
        borderColor: color, borderWidth: 3 * scale,
        boxShadow: values[sensorId] > 0 ? `0px 0px ${12 * scale}px ${withAlpha(color, 0.75)}` : undefined,
      }]}>
        <View style={{ width: 10 * scale, height: 10 * scale, borderRadius: 5 * scale, backgroundColor: color }} />
      </View>;
    })}
  </View>;
}

export function FootMap({ heatMap, offline = false }: { heatMap?: HeatMap | null; offline?: boolean }) {
  const { width: screenWidth } = useWindowDimensions();
  const availableWidth = Math.min(300, screenWidth - 80);
  const footWidth = Math.min(120, Math.max(0, (availableWidth - 28) / 2));
  const footHeight = footWidth * 250 / 120;
  const leftStatus = offline ? 'Offline' : heatMap?.left.status ?? 'Waiting';
  const rightStatus = offline ? 'Offline' : heatMap?.right.status ?? 'Waiting';
  return <View style={[styles.map, { height: footHeight + statusSpacing + statusLineHeight }]} accessibilityLabel="Dotted pressure map for left and right feet">
    <View style={[styles.footColumn, { width: footWidth }]}>
      <Foot side="left" data={heatMap?.left} width={footWidth} offline={offline} />
      <Text style={[styles.status, { color: offline ? AppColors.muted : statusColor(heatMap?.left.status) }]}>{leftStatus}</Text>
    </View>
    <View style={[styles.footColumn, { width: footWidth }]}>
      <Foot side="right" data={heatMap?.right} width={footWidth} offline={offline} />
      <Text style={[styles.status, { color: offline ? AppColors.muted : statusColor(heatMap?.right.status) }]}>{rightStatus}</Text>
    </View>
  </View>;
}

const styles = StyleSheet.create({
  map: { position: 'relative', width: '100%', maxWidth: 300, alignSelf: 'center', flexDirection: 'row', justifyContent: 'space-between', paddingHorizontal: 8, marginTop: 8 },
  footColumn: { alignItems: 'center' },
  status: { width: '100%', marginTop: statusSpacing, textAlign: 'center', fontSize: 13, lineHeight: statusLineHeight, fontWeight: '700', textTransform: 'capitalize' },
  footprint: { position: 'absolute', top: 0, left: 0, tintColor: AppColors.text, opacity: 0.14 },
  smallDot: { position: 'absolute' },
  sensorDot: { position: 'absolute', alignItems: 'center', justifyContent: 'center' },
});
