export const SENSOR_IDS = [
  'heel',
  'midfoot_medial',
  'midfoot_lateral',
  'forefoot_medial',
  'forefoot_lateral',
] as const;

export type SensorId = (typeof SENSOR_IDS)[number];
export type FootSide = 'left' | 'right';
export type ContactLevel = 'none' | 'low' | 'medium' | 'high';
export type FootStatus = 'balanced' | 'overloaded' | 'heel heavy' | 'forefoot heavy';
export type Period = 'day' | 'week' | 'month' | 'year';

export type SensorReading = { sensorId: SensorId; rawGrams: number };
export type SensorPacket = {
  timestamp: string;
  sequence: number;
  timeZone: string;
  left: SensorReading[];
  right: SensorReading[];
};

export type SensorHeatMap = SensorReading & { contact: ContactLevel; grams: number };
export type FootHeatMap = {
  side: FootSide;
  sensors: SensorHeatMap[];
  totalGrams: number;
  status: FootStatus;
};
export type HeatMap = {
  timestamp: string;
  left: FootHeatMap;
  right: FootHeatMap;
  balanceScore: number;
};

export type Statistics = {
  period: Period;
  startAt: string;
  endAt: string;
  avgBalanceScore: number | null;
  improvementToLast: number | null;
  overview: string;
  sampleCount: number;
};

export interface TelemetrySource {
  start(emit: (packet: SensorPacket) => void): () => void;
}
