import { describe, expect, it } from 'vitest';
import { toComparison, toCompound, toLap, toTrace } from './adapters';
import type { Comparison, Lap as ApiLap } from './types';
import type { Lap } from '@/types';

const viewLap: Lap = {
  id: 12,
  sessionId: 7,
  driverId: '16',
  lapNumber: 4,
  lapTimeSeconds: 80.1,
  sector1Seconds: null,
  sector2Seconds: null,
  sector3Seconds: null,
  compound: 'SOFT',
  tyreAgeLaps: null,
  isPersonalBest: false,
  valid: true,
  telemetryStatus: 'available',
  hasTelemetry: true,
};

const apiLap = (id: number, driverNumber: string, abbreviation: string): ApiLap => ({
  id,
  session_id: 7,
  driver_number: driverNumber,
  driver_abbreviation: abbreviation,
  lap_number: 4,
  lap_time_seconds: 80.1,
  sector1_seconds: null,
  sector2_seconds: null,
  sector3_seconds: null,
  stint_number: null,
  compound: 'SOFT',
  tyre_life_laps: null,
  is_fresh_tyre: null,
  is_personal_best: false,
  is_deleted: false,
  telemetry_status: 'available',
  telemetry_failure_reason: null,
  has_telemetry: true,
});

const provenance = {
  dataset_id: 1,
  row_count: 2,
  columns: ['Speed'],
  storage_schema_version: 1,
  checksum: 'a'.repeat(64),
  fastf1_version: '3.9.0',
};

function comparisonWithIntervals(): Comparison {
  return {
    session_id: 7,
    reference: apiLap(12, '16', 'LEC'),
    target: apiLap(15, '1', 'VER'),
    reference_provenance: provenance,
    target_provenance: { ...provenance, dataset_id: 2 },
    alignment: {
      algorithm: 'distance-grid-v1',
      spacing_m: 5,
      start_m: 0,
      end_m: 10,
      point_count: 3,
      max_gap_m: 50,
      lap_count: 2,
    },
    distance_m: [0, 5, 10],
    laps: [],
    delta: {
      sign_convention: 'target_elapsed - reference_elapsed',
      values: [0, null, 0.1],
      valid_count: 2,
      point_count: 3,
    },
    intervals: {
      config: {
        noise_seconds: 0.0005,
        min_delta_seconds: 0.02,
        min_interval_distance_m: 50,
      },
      net_change_seconds: 0.1,
      intervals: [
        {
          start_m: 0,
          end_m: 5,
          distance_m: 5,
          start_delta_seconds: 0,
          end_delta_seconds: 0.1,
          net_change_seconds: 0.1,
          classification: 'losing',
          point_count: 2,
        },
        {
          start_m: 5,
          end_m: 10,
          distance_m: 5,
          start_delta_seconds: null,
          end_delta_seconds: null,
          net_change_seconds: null,
          classification: 'neutral',
          point_count: 1,
        },
      ],
    },
    warnings: [],
  };
}

describe('API adapters', () => {
  it('builds one sample per aligned distance that has a speed value', () => {
    const trace = toTrace(
      viewLap,
      [
        { name: 'Speed', unit: 'km/h', category: 'continuous', values: [100, null, 120] },
        { name: 'Throttle', unit: '%', category: 'continuous', values: [10, 50, 90] },
      ],
      [0, 5, 10],
      5,
    );

    expect(trace?.samples).toEqual([
      { distanceM: 0, speedKph: 100, throttlePct: 10, brake: null, gear: null, rpm: null, drs: null },
      { distanceM: 10, speedKph: 120, throttlePct: 90, brake: null, gear: null, rpm: null, drs: null },
    ]);
    expect(trace?.lapId).toBe(12);
    expect(trace?.sampleIntervalM).toBe(5);
  });

  it('maps the API channel names onto view fields', () => {
    const trace = toTrace(
      viewLap,
      [
        { name: 'Speed', unit: 'km/h', category: 'continuous', values: [100] },
        { name: 'Throttle', unit: '%', category: 'continuous', values: [40] },
        { name: 'Brake', unit: 'state', category: 'discrete', values: [1] },
        { name: 'nGear', unit: 'gear', category: 'discrete', values: [4] },
        { name: 'RPM', unit: 'rpm', category: 'continuous', values: [9000] },
        { name: 'DRS', unit: 'code', category: 'discrete', values: [14] },
      ],
      [0],
      5,
    );

    expect(trace?.samples[0]).toMatchObject({
      speedKph: 100,
      throttlePct: 40,
      brake: 1,
      gear: 4,
      rpm: 9000,
      drs: 14,
    });
  });

  it('refuses to build a trace the API did not supply a Speed channel for', () => {
    expect(toTrace(viewLap, [], [0, 5], 5)).toBeNull();
    expect(
      toTrace(viewLap, [{ name: 'Throttle', unit: '%', category: 'continuous', values: [10, 20] }], [0, 5], 5),
    ).toBeNull();
  });

  it('refuses a Speed channel whose values are all missing', () => {
    expect(
      toTrace(
        viewLap,
        [{ name: 'Speed', unit: 'km/h', category: 'continuous', values: [null, null] }],
        [0, 5],
        5,
      ),
    ).toBeNull();
  });

  it('drops null delta points instead of plotting them as zero', () => {
    const result = toComparison(comparisonWithIntervals());

    expect(result.deltaSeries).toEqual([
      { distanceM: 0, deltaSeconds: 0 },
      { distanceM: 10, deltaSeconds: 0.1 },
    ]);
    expect(result.validCount).toBe(2);
    expect(result.pointCount).toBe(3);
    expect(result.finalDeltaSeconds).toBe(0.1);
  });

  it('keeps the comparison interval classifications returned by the API', () => {
    const result = toComparison(comparisonWithIntervals());

    expect(result.gainIntervals.map((interval) => interval.classification)).toEqual(['losing']);
    expect(result.gainIntervals[0]).toEqual({
      startM: 0,
      endM: 5,
      gainSeconds: 0.1,
      classification: 'losing',
    });
  });

  it('drops an interval whose net change is missing instead of reporting 0 s', () => {
    const result = toComparison(comparisonWithIntervals());

    expect(result.gainIntervals).toHaveLength(1);
    expect(result.gainIntervals.some((interval) => interval.gainSeconds === 0)).toBe(false);
  });

  it('normalises compounds the UI does not know', () => {
    expect(toCompound('SOFT')).toBe('SOFT');
    expect(toCompound('HYPERSOFT')).toBe('UNKNOWN');
    expect(toCompound(null)).toBe('UNKNOWN');
  });

  it('derives validity from a timed, non-deleted lap', () => {
    expect(toLap(apiLap(1, '16', 'LEC'))).toMatchObject({
      id: 1,
      driverId: '16',
      valid: true,
      hasTelemetry: true,
      telemetryStatus: 'available',
    });
    expect(toLap({ ...apiLap(2, '1', 'VER'), is_deleted: true })).toMatchObject({ valid: false });
    expect(toLap({ ...apiLap(3, '1', 'VER'), lap_time_seconds: null })).toMatchObject({
      valid: false,
    });
  });
});
