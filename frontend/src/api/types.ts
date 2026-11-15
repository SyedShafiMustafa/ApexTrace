/**
 * TypeScript mirrors of the ApexTrace API response schemas.
 *
 * These are transcribed from the live OpenAPI response bodies rather than from a
 * desired UI shape. Fields the API does not return are absent by design.
 */

export interface Page<T> {
  items: T[];
  meta: {
    limit: number;
    offset: number;
    total: number;
    returned: number;
  };
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
}

export interface ReadinessCheck {
  name: string;
  ready: boolean;
  detail: string;
}

export interface ReadinessResponse {
  status: 'ready' | 'degraded';
  service: string;
  version: string;
  checks: ReadinessCheck[];
}

export interface Season {
  id: number;
  year: number;
}

export interface EventSummary {
  id: number;
  season_id: number;
  year: number;
  round_number: number;
  name: string;
  country: string | null;
  location: string | null;
  event_date: string | null;
}

export type SessionStatus = 'pending' | 'completed' | 'partial';
export type TelemetryStatus = 'pending' | 'available' | 'unavailable' | 'failed';

export interface SessionSummary {
  id: number;
  event_id: number;
  code: string;
  name: string;
  session_date: string | null;
  session_start: string | null;
  session_end: string | null;
  status: SessionStatus;
  fastf1_version: string | null;
  last_ingested_at: string | null;
  driver_count: number;
  lap_count: number;
}

export interface SessionDetail extends SessionSummary {
  event: EventSummary;
  season: Season;
}

export interface Driver {
  id: number;
  driver_number: string;
  abbreviation: string;
  full_name: string | null;
  team_name: string | null;
  team_color: string | null;
}

export interface Lap {
  id: number;
  session_id: number;
  driver_number: string;
  driver_abbreviation: string;
  lap_number: number;
  lap_time_seconds: number | null;
  sector1_seconds: number | null;
  sector2_seconds: number | null;
  sector3_seconds: number | null;
  stint_number: number | null;
  compound: string | null;
  tyre_life_laps: number | null;
  is_fresh_tyre: boolean | null;
  is_personal_best: boolean | null;
  is_deleted: boolean | null;
  telemetry_status: TelemetryStatus;
  telemetry_failure_reason: string | null;
  has_telemetry: boolean;
}

export interface ChannelInfo {
  name: string;
  unit: string;
  category: 'continuous' | 'discrete' | 'boolean' | string;
  description?: string;
}

export interface ChannelRegistry {
  channels: ChannelInfo[];
  default_channels: string[];
  alignable_count: number;
}

export interface Provenance {
  dataset_id: number;
  row_count: number;
  columns: string[];
  storage_schema_version: number;
  checksum: string;
  fastf1_version: string;
}

export interface Alignment {
  algorithm: string;
  spacing_m: number;
  start_m: number;
  end_m: number;
  point_count: number;
  max_gap_m: number;
  lap_count: number;
}

export interface ChannelSeries {
  name: string;
  unit: string;
  category: string;
  values: Array<number | null>;
  valid_count?: number;
  point_count?: number;
}

export interface Warning {
  code: string;
  message: string;
}

export interface LapTelemetry {
  session_id: number;
  lap: Lap;
  provenance: Provenance;
  alignment: Alignment;
  distance_m: number[];
  elapsed_seconds: Array<number | null>;
  channels: ChannelSeries[];
  warnings: Warning[];
}

export interface DeltaSeries {
  sign_convention: string;
  values: Array<number | null>;
  valid_count: number;
  point_count: number;
}

export interface Interval {
  start_m: number;
  end_m: number;
  distance_m: number;
  start_delta_seconds: number | null;
  end_delta_seconds: number | null;
  net_change_seconds: number | null;
  classification: string;
  point_count: number;
}

export interface IntervalSummary {
  config: {
    noise_seconds: number;
    min_delta_seconds: number;
    min_interval_distance_m: number;
  };
  net_change_seconds: number | null;
  intervals: Interval[];
}

export interface Comparison {
  session_id: number;
  reference: Lap;
  target: Lap;
  reference_provenance: Provenance;
  target_provenance: Provenance;
  alignment: Alignment;
  distance_m: number[];
  laps: Array<{ role: 'reference' | 'target'; channels: ChannelSeries[] }>;
  delta: DeltaSeries;
  intervals: IntervalSummary;
  warnings: Warning[];
}

export interface CornerWindow {
  algorithm: string;
  version: string;
  marker_distance_m: number;
  entry_distance_m: number;
  exit_distance_m: number;
  min_speed_window: { start_m: number; end_m: number };
  braking_search_window: { start_m: number; end_m: number };
  max_gap_m: number;
  min_valid_speed_samples: number;
  wraps_start_finish: boolean;
  lap_length_m: number | null;
  wrapped_entry_distance_m: number | null;
  wrapped_exit_distance_m: number | null;
}

export interface Corner {
  number: number;
  letter: string;
  label: string;
  source_index: number;
  marker_distance_m: number;
  coordinate: { x: number; y: number };
  angle: number;
  window: CornerWindow;
}

export interface CornerCircuitInfo {
  circuit_id: number;
  circuit_name: string;
  rotation: number;
  corner_count: number;
  source: string;
  fastf1_version: string;
  generated_at: string;
  reference_lap: {
    driver_number: string;
    lap_number: number;
    lap_time_seconds: number | null;
  } | null;
}

export interface CornerWindowConfig {
  algorithm: string;
  version: string;
  source: string;
  approach_m: number;
  entry_before_marker_m: number;
  min_speed_pre_marker_m: number;
  min_speed_post_marker_m: number;
  exit_after_marker_m: number;
  max_gap_m: number;
  min_valid_speed_samples: number;
}

export interface CornerList {
  circuit: CornerCircuitInfo;
  window_config: CornerWindowConfig;
  items: Corner[];
  meta: { limit: number; offset: number; total: number; returned: number };
}

export type CornerMetricStatus = 'available' | 'not_observed' | 'unavailable' | 'incomplete';

export interface CornerMetric {
  status: CornerMetricStatus;
  reason: string;
  warnings: string[];
  distance_m?: number | null;
  speed_kmh?: number | null;
}

export interface CornerMetrics {
  braking: CornerMetric;
  entry_speed: CornerMetric;
  min_speed: CornerMetric;
  exit_speed: CornerMetric;
}

export interface CornerDetail {
  session_id: number;
  circuit: CornerCircuitInfo;
  window_config: CornerWindowConfig;
  corner: Corner;
  lap: Lap | null;
  metrics: CornerMetrics | null;
  warnings: Warning[];
}
