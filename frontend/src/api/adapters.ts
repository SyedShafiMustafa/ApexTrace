/**
 * Adapters between API response schemas and the view types the charts render.
 *
 * Every value here is either copied from a response or computed by simple
 * arithmetic over returned samples. Nothing is synthesised.
 */

import type {
  ChannelSeries,
  Comparison,
  CornerMetrics as ApiCornerMetrics,
  CornerMetric as ApiCornerMetric,
  Driver as ApiDriver,
  Lap as ApiLap,
} from './types';
import type {
  ComparisonResult,
  Compound,
  CornerMetrics,
  Driver,
  Lap,
  MetricStatus,
  TelemetrySample,
  TelemetryTrace,
} from '@/types';

const COMPOUNDS: readonly string[] = ['SOFT', 'MEDIUM', 'HARD', 'INTERMEDIATE', 'WET'];

export function toCompound(value: string | null): Compound {
  return value && COMPOUNDS.includes(value) ? (value as Compound) : 'UNKNOWN';
}

/**
 * Server team colours are stored as six hex digits without `#`.
 */
function teamColor(value: string | null): string {
  if (!value) return '#8b93a1';
  return value.startsWith('#') ? value : `#${value}`;
}

function splitName(fullName: string | null): { firstName: string; lastName: string } {
  if (!fullName) return { firstName: '', lastName: '' };
  const parts = fullName.trim().split(/\s+/);
  return { firstName: parts[0] ?? '', lastName: parts.slice(1).join(' ') || parts[0] || '' };
}

export function toDriver(driver: ApiDriver): Driver {
  const fullName = driver.full_name ?? driver.abbreviation;
  const { firstName, lastName } = splitName(fullName);
  return {
    id: driver.driver_number,
    code: driver.abbreviation,
    number: Number(driver.driver_number) || 0,
    firstName,
    lastName,
    fullName,
    team: driver.team_name ?? '—',
    teamColor: teamColor(driver.team_color),
    country: null,
  };
}

export function driverMap(drivers: ApiDriver[]): Map<string, Driver> {
  return new Map(drivers.map((driver) => [String(driver.driver_number), toDriver(driver)]));
}

export function isTimed(lap: ApiLap): boolean {
  return lap.lap_time_seconds !== null && !lap.is_deleted;
}

export function toLap(lap: ApiLap): Lap {
  return {
    id: lap.id,
    sessionId: lap.session_id,
    driverId: lap.driver_number,
    lapNumber: lap.lap_number,
    lapTimeSeconds: lap.lap_time_seconds,
    sector1Seconds: lap.sector1_seconds,
    sector2Seconds: lap.sector2_seconds,
    sector3Seconds: lap.sector3_seconds,
    compound: toCompound(lap.compound),
    tyreAgeLaps: lap.tyre_life_laps,
    isPersonalBest: lap.is_personal_best === true,
    valid: isTimed(lap),
    telemetryStatus: lap.telemetry_status,
    hasTelemetry: lap.has_telemetry,
  };
}

function channelValues(channels: ChannelSeries[], name: string): Array<number | null> | null {
  const channel = channels.find((entry) => entry.name.toLowerCase() === name.toLowerCase());
  return channel ? channel.values : null;
}

/**
 * Build a chart trace from returned channel series.
 *
 * Returns null when the API did not return a Speed channel: a trace without
 * speed cannot be plotted honestly.
 */
export function toTrace(
  lap: Lap,
  channels: ChannelSeries[],
  distanceM: number[],
  spacingM: number,
): TelemetryTrace | null {
  const speed = channelValues(channels, 'Speed');
  if (!speed) return null;

  const throttle = channelValues(channels, 'Throttle');
  const brake = channelValues(channels, 'Brake');
  const gear = channelValues(channels, 'nGear');
  const rpm = channelValues(channels, 'RPM');
  const drs = channelValues(channels, 'DRS');

  // A Speed channel can be present but entirely null (for example when every
  // grid point fell into a gap). That is not a usable trace, so report it as
  // unavailable instead of returning an empty one.
  if (!speed.some((value) => value !== null && value !== undefined)) return null;

  const samples: TelemetrySample[] = [];
  for (let index = 0; index < distanceM.length; index += 1) {
    const speedValue = speed[index] ?? null;
    if (speedValue === null) continue;
    samples.push({
      distanceM: distanceM[index],
      speedKph: speedValue,
      throttlePct: throttle?.[index] ?? null,
      brake: brake?.[index] ?? null,
      gear: gear?.[index] ?? null,
      rpm: rpm?.[index] ?? null,
      drs: drs?.[index] ?? null,
    });
  }

  return {
    lapId: lap.id,
    driverId: lap.driverId,
    sampleIntervalM: spacingM,
    samples,
  };
}

export function traceWindow(trace: TelemetryTrace, startM: number, endM: number): TelemetryTrace {
  return {
    ...trace,
    samples: trace.samples.filter(
      (sample) => sample.distanceM >= startM && sample.distanceM <= endM,
    ),
  };
}

export function toComparison(comparison: Comparison): ComparisonResult {
  const deltaSeries = comparison.distance_m.flatMap((distance, index) => {
    const value = comparison.delta.values[index];
    return value === null || value === undefined ? [] : [{ distanceM: distance, deltaSeconds: value }];
  });

  // A null net change means the interval's magnitude is unknown, not zero.
  // Drop it rather than fabricating a neutral 0 s gain.
  const gainIntervals = comparison.intervals.intervals.flatMap((interval) =>
    interval.net_change_seconds === null
      ? []
      : [
          {
            startM: interval.start_m,
            endM: interval.end_m,
            gainSeconds: interval.net_change_seconds,
            classification: interval.classification,
          },
        ],
  );

  return {
    sessionId: comparison.session_id,
    referenceLapId: comparison.reference.id,
    targetLapId: comparison.target.id,
    deltaSeries,
    finalDeltaSeconds: comparison.intervals.net_change_seconds,
    signConvention: comparison.delta.sign_convention,
    validCount: comparison.delta.valid_count,
    pointCount: comparison.delta.point_count,
    gainIntervals,
  };
}

function metricField(metric: ApiCornerMetric | undefined): number | null {
  if (!metric || metric.status !== 'available') return null;
  return metric.speed_kmh ?? metric.distance_m ?? null;
}

function overallStatus(metrics: ApiCornerMetrics): MetricStatus {
  const statuses = [
    metrics.braking.status,
    metrics.entry_speed.status,
    metrics.min_speed.status,
    metrics.exit_speed.status,
  ];
  const available = statuses.filter((status) => status === 'available').length;
  if (available === statuses.length) return 'available';
  return available > 0 ? 'partial' : 'unavailable';
}

const METRIC_LABELS: Array<[keyof ApiCornerMetrics, string]> = [
  ['braking', 'Braking'],
  ['entry_speed', 'Entry speed'],
  ['min_speed', 'Minimum speed'],
  ['exit_speed', 'Exit speed'],
];

export function toCornerMetrics(
  cornerId: string,
  metrics: ApiCornerMetrics | null,
  warnings: string[] = [],
): CornerMetrics {
  if (!metrics) {
    return {
      cornerId,
      brakingPointM: null,
      entrySpeedKph: null,
      minSpeedKph: null,
      minSpeedDistanceM: null,
      exitSpeedKph: null,
      status: 'unavailable',
      warnings,
    };
  }

  const explanations = METRIC_LABELS.filter(([key]) => metrics[key].status !== 'available').map(
    ([key, label]) => `${label}: ${metrics[key].reason}`,
  );

  return {
    cornerId,
    brakingPointM:
      metrics.braking.status === 'available' ? (metrics.braking.distance_m ?? null) : null,
    entrySpeedKph:
      metrics.entry_speed.status === 'available' ? (metrics.entry_speed.speed_kmh ?? null) : null,
    minSpeedKph:
      metrics.min_speed.status === 'available' ? (metrics.min_speed.speed_kmh ?? null) : null,
    minSpeedDistanceM:
      metrics.min_speed.status === 'available' ? (metrics.min_speed.distance_m ?? null) : null,
    exitSpeedKph:
      metrics.exit_speed.status === 'available' ? (metrics.exit_speed.speed_kmh ?? null) : null,
    status: overallStatus(metrics),
    warnings: [...warnings, ...explanations],
  };
}

export function cornerDelta(
  reference: CornerMetrics,
  target: CornerMetrics,
): { brakingPointM: number | null; entrySpeedKph: number | null; minSpeedKph: number | null; exitSpeedKph: number | null } {
  const diff = (a: number | null, b: number | null) => (a === null || b === null ? null : b - a);
  return {
    brakingPointM: diff(reference.brakingPointM, target.brakingPointM),
    entrySpeedKph: diff(reference.entrySpeedKph, target.entrySpeedKph),
    minSpeedKph: diff(reference.minSpeedKph, target.minSpeedKph),
    exitSpeedKph: diff(reference.exitSpeedKph, target.exitSpeedKph),
  };
}

export { metricField };
