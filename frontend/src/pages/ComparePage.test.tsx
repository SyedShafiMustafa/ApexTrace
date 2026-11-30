import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/client';
import type { Comparison, Lap as ApiLap, SessionDetail } from '@/api/types';
import type { DisplaySettings, Driver, Lap } from '@/types';
import { ComparePage } from './ComparePage';

const mocks = vi.hoisted(() => ({
  compare: vi.fn(),
  useApp: vi.fn(),
  selectTargetDriver: vi.fn(),
}));

vi.mock('@/api/endpoints', () => ({ api: { compare: mocks.compare } }));
vi.mock('@/context/AppContext', () => ({ useApp: mocks.useApp }));
vi.mock('@/charts/TelemetryComparisonChart', () => ({
  TelemetryComparisonChart: () => <div data-testid="telemetry-comparison-chart" />,
}));
vi.mock('@/charts/DeltaChart', () => ({
  DeltaChart: () => <div data-testid="delta-chart" />,
}));

const settings: DisplaySettings = {
  showSourceBadges: true,
  compactTables: false,
  units: 'metric',
  chartAnimations: false,
  reducedMotion: true,
};

const drivers: Driver[] = [
  {
    id: '16',
    code: 'LEC',
    number: 16,
    firstName: 'Charles',
    lastName: 'Leclerc',
    fullName: 'Charles Leclerc',
    team: 'Ferrari',
    teamColor: '#dc0000',
    country: null,
  },
  {
    id: '1',
    code: 'VER',
    number: 1,
    firstName: 'Max',
    lastName: 'Verstappen',
    fullName: 'Max Verstappen',
    team: 'Red Bull',
    teamColor: '#0600ef',
    country: null,
  },
];

const laps: Lap[] = [
  {
    id: 12,
    sessionId: 7,
    driverId: '16',
    lapNumber: 4,
    lapTimeSeconds: 80.1,
    sector1Seconds: null,
    sector2Seconds: null,
    sector3Seconds: null,
    compound: 'SOFT',
    tyreAgeLaps: 2,
    isPersonalBest: true,
    valid: true,
    telemetryStatus: 'available',
    hasTelemetry: true,
  },
  {
    id: 15,
    sessionId: 7,
    driverId: '1',
    lapNumber: 6,
    lapTimeSeconds: 80.2,
    sector1Seconds: null,
    sector2Seconds: null,
    sector3Seconds: null,
    compound: 'MEDIUM',
    tyreAgeLaps: 3,
    isPersonalBest: true,
    valid: true,
    telemetryStatus: 'available',
    hasTelemetry: true,
  },
];

const session: SessionDetail = {
  id: 7,
  event_id: 3,
  code: 'Q',
  name: 'Qualifying',
  session_date: '2022-09-10T13:00:00Z',
  session_start: null,
  session_end: null,
  status: 'completed',
  fastf1_version: '3.9.0',
  last_ingested_at: null,
  driver_count: 2,
  lap_count: 2,
  event: {
    id: 3,
    season_id: 1,
    year: 2022,
    round_number: 16,
    name: 'Italian Grand Prix',
    country: 'Italy',
    location: 'Monza',
    event_date: '2022-09-11',
  },
  season: { id: 1, year: 2022 },
};

const apiLap = (lap: Lap, abbreviation: string): ApiLap => ({
  id: lap.id,
  session_id: lap.sessionId,
  driver_number: lap.driverId,
  driver_abbreviation: abbreviation,
  lap_number: lap.lapNumber,
  lap_time_seconds: lap.lapTimeSeconds,
  sector1_seconds: null,
  sector2_seconds: null,
  sector3_seconds: null,
  stint_number: null,
  compound: lap.compound,
  tyre_life_laps: lap.tyreAgeLaps,
  is_fresh_tyre: null,
  is_personal_best: lap.isPersonalBest,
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

function comparisonResponse(): Comparison {
  return {
    session_id: 7,
    reference: apiLap(laps[0], 'LEC'),
    target: apiLap(laps[1], 'VER'),
    reference_provenance: provenance,
    target_provenance: { ...provenance, dataset_id: 2 },
    alignment: {
      algorithm: 'distance-grid-v1',
      spacing_m: 5,
      start_m: 0,
      end_m: 5,
      point_count: 2,
      max_gap_m: 50,
      lap_count: 2,
    },
    distance_m: [0, 5],
    laps: [
      {
        role: 'reference',
        channels: [{ name: 'Speed', unit: 'km/h', category: 'continuous', values: [100, 110] }],
      },
      {
        role: 'target',
        channels: [{ name: 'Speed', unit: 'km/h', category: 'continuous', values: [95, 105] }],
      },
    ],
    delta: {
      sign_convention: 'target_elapsed - reference_elapsed',
      values: [0, 0.1],
      valid_count: 2,
      point_count: 2,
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
      ],
    },
    warnings: [],
  };
}

describe('ComparePage', () => {
  beforeEach(() => {
    mocks.compare.mockReset();
    mocks.selectTargetDriver.mockReset();
    mocks.compare.mockResolvedValue(comparisonResponse());
    mocks.useApp.mockReturnValue({
      session,
      sessionId: 7,
      drivers,
      laps,
      settings,
      loading: false,
      error: null,
      reload: vi.fn(),
      referenceDriver: drivers[0],
      targetDriver: drivers[1],
      referenceDriverId: '16',
      targetDriverId: '1',
      referenceLapId: 12,
      targetLapId: 15,
      referenceLap: laps[0],
      targetLap: laps[1],
      selectReferenceDriver: vi.fn(),
      selectTargetDriver: mocks.selectTargetDriver,
      selectReferenceLap: vi.fn(),
      selectTargetLap: vi.fn(),
      swapDrivers: vi.fn(),
    });
  });

  it('loads the selected lap pair from the API and exposes driver selection', async () => {
    render(<ComparePage />);

    expect(await screen.findByTestId('telemetry-comparison-chart')).toBeInTheDocument();
    expect(screen.getByTestId('delta-chart')).toBeInTheDocument();
    await waitFor(() =>
      expect(mocks.compare).toHaveBeenCalledWith(7, 12, 15, expect.any(AbortSignal)),
    );

    const driverSelects = screen.getAllByLabelText('Driver');
    fireEvent.change(driverSelects[1], { target: { value: '16' } });
    expect(mocks.selectTargetDriver).toHaveBeenCalledWith('16');
  });

  it('reports a failed comparison and retries it without losing the page', async () => {
    mocks.compare.mockRejectedValue(new ApiError('comparison failed upstream', 500));
    render(<ComparePage />);

    expect(await screen.findByText('Request failed (HTTP 500)')).toBeInTheDocument();
    expect(screen.getByText('comparison failed upstream')).toBeInTheDocument();
    expect(screen.queryByTestId('telemetry-comparison-chart')).not.toBeInTheDocument();

    mocks.compare.mockResolvedValue(comparisonResponse());
    fireEvent.click(screen.getByRole('button', { name: /retry/i }));

    expect(await screen.findByTestId('telemetry-comparison-chart')).toBeInTheDocument();
    await waitFor(() => expect(mocks.compare).toHaveBeenCalledTimes(2));
  });
});
