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
export type SourceMetadata = {
  mode: 'real' | 'simulation' | 'mixed';
  deviceId?: string;
  firmwareProfile?: 'main' | 'hw';
  receivedAt?: string;
  deviceTimestampMs?: number;
  physicalReadings?: { side: FootSide; sensorId: SensorId; rawAdc: number }[];
};
export type SensorPacket = {
  timestamp: string;
  sequence: number;
  timeZone: string;
  source?: SourceMetadata;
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
  source?: SourceMetadata;
};

export type Statistics = {
  period: Period;
  startAt: string;
  endAt: string;
  avgBalanceScore: number | null;
  improvementToLast: number | null;
  overview: string;
  sampleCount: number;
  dataset: 'real' | 'demo';
};

export interface TelemetrySource {
  start(emit: (packet: SensorPacket) => void): () => void;
}

/* Analysis server results, served through the backend's /api/v1/analysis endpoints. */
export type AnalysisFeatures = {
  cadence_spm?: number | null;
  stance_time_s?: number | null;
  asym_load_pct?: number | null;
  heel_frac?: number | null;
  forefoot_frac?: number | null;
  stride_cv?: number | null;
};
export type AnalysisWindow = { window_idx: number; activity: string; activity_conf: number; features: AnalysisFeatures };
export type AnalysisFatigue = { available: boolean; index: number | null; level: string | null; reason?: string };
export type AnalysisInsight = { id: string; kind: string; severity: 'info' | 'warning' | 'alert' | string; title: string; message: string };
export type AnalysisLive = {
  recording: boolean;
  sessionId?: string | null;
  analysisAvailable?: boolean;
  window?: AnalysisWindow | null;
  fatigue?: AnalysisFatigue | null;
  alerts?: AnalysisInsight[];
};
export type AnalysisSession = { id: string; status: string; title: string; started_at: string; detected_activity?: string | null; duration_s?: number | null };
export type AnalysisReport = {
  session: AnalysisSession;
  duration_s: number;
  gait: { dominant: string | null } | null;
  features: AnalysisFeatures | null;
  fatigue: AnalysisFatigue | null;
  coaching: { message: string; tips: { title: string; detail: string }[]; source: string } | null;
  insights: AnalysisInsight[];
};
