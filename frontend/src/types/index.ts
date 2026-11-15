/**
 * Frontend view types.
 *
 * These are deliberately narrower than the API schemas: they contain only the
 * fields the dashboard actually renders, and fields the API does not provide
 * (weather, standings, race positions, circuit geometry, per-lap top speed)
 * simply do not exist here.
 */

export type Compound = 'SOFT' | 'MEDIUM' | 'HARD' | 'INTERMEDIATE' | 'WET' | 'UNKNOWN';

export type MetricStatus = 'available' | 'partial' | 'unavailable';

export type TelemetryChannelKey = 'speed' | 'throttle' | 'brake' | 'gear' | 'rpm' | 'drs';

export interface Driver {
  /** Driver number from the API, used as the stable selection id. */
  id: string;
  code: string;
  number: number;
  firstName: string;
  lastName: string;
  fullName: string;
  team: string;
  teamColor: string;
  /** Not exposed by the API; rendered as “—” rather than invented. */
  country: null;
}

export type TelemetryStatus = 'pending' | 'available' | 'unavailable' | 'failed';

export interface Lap {
  id: number;
  sessionId: number;
  /** Driver number. */
  driverId: string;
  lapNumber: number;
  lapTimeSeconds: number | null;
  sector1Seconds: number | null;
  sector2Seconds: number | null;
  sector3Seconds: number | null;
  compound: Compound;
  tyreAgeLaps: number | null;
  isPersonalBest: boolean;
  valid: boolean;
  telemetryStatus: TelemetryStatus;
  hasTelemetry: boolean;
}

export interface TelemetrySample {
  distanceM: number;
  speedKph: number | null;
  throttlePct: number | null;
  /** Raw brake channel: 0/1 state from the API, or null when absent. */
  brake: number | null;
  gear: number | null;
  rpm: number | null;
  /** 0 = off, 1 = available, 2 = open. */
  drs: number | null;
}

export interface TelemetryTrace {
  lapId: number;
  driverId: string;
  sampleIntervalM: number;
  samples: TelemetrySample[];
}

export interface TelemetryChannelMeta {
  key: TelemetryChannelKey;
  label: string;
  unit: string;
  domain: [number, number];
  color: string;
  step: boolean;
  decimals: number;
}

export interface CornerMetrics {
  cornerId: string;
  brakingPointM: number | null;
  entrySpeedKph: number | null;
  minSpeedKph: number | null;
  minSpeedDistanceM: number | null;
  exitSpeedKph: number | null;
  status: MetricStatus;
  warnings: string[];
}

export interface CornerMetricDelta {
  brakingPointM: number | null;
  entrySpeedKph: number | null;
  minSpeedKph: number | null;
  exitSpeedKph: number | null;
}

export interface CornerComparison {
  cornerId: string;
  reference: CornerMetrics;
  target: CornerMetrics;
  delta: CornerMetricDelta;
}

export interface DeltaPoint {
  distanceM: number;
  deltaSeconds: number;
}

export interface GainInterval {
  startM: number;
  endM: number;
  gainSeconds: number;
  classification: string;
}

export interface ComparisonResult {
  sessionId: number;
  referenceLapId: number;
  targetLapId: number;
  deltaSeries: DeltaPoint[];
  finalDeltaSeconds: number | null;
  gainIntervals: GainInterval[];
  signConvention: string;
  validCount: number;
  pointCount: number;
}

export interface DataAvailabilityRow {
  dataset: string;
  scope: string;
  status: MetricStatus;
  detail: string;
}

export interface DisplaySettings {
  showSourceBadges: boolean;
  compactTables: boolean;
  units: 'metric' | 'imperial';
  chartAnimations: boolean;
  reducedMotion: boolean;
}
