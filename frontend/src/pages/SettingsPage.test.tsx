import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/api/client';
import type { CornerList, HealthResponse, ReadinessResponse } from '@/api/types';
import type { DisplaySettings } from '@/types';
import { SettingsPage } from './SettingsPage';

const mocks = vi.hoisted(() => ({
  health: vi.fn(),
  readiness: vi.fn(),
  corners: vi.fn(),
  useApp: vi.fn(),
  updateSettings: vi.fn(),
  resetSettings: vi.fn(),
}));

vi.mock('@/api/endpoints', () => ({
  api: { health: mocks.health, readiness: mocks.readiness, corners: mocks.corners },
}));
vi.mock('@/context/AppContext', () => ({ useApp: mocks.useApp }));

const settings: DisplaySettings = {
  showSourceBadges: true,
  compactTables: false,
  units: 'metric',
  chartAnimations: true,
  reducedMotion: false,
};

const health: HealthResponse = { status: 'ok', service: 'ApexTrace', version: '0.1.0' };

const readiness: ReadinessResponse = {
  status: 'ready',
  service: 'ApexTrace',
  version: '0.1.0',
  checks: [
    { name: 'database', ready: true, detail: '7 tables present' },
    { name: 'telemetry_directory', ready: true, detail: 'data/telemetry' },
  ],
};

// The Settings row reports the circuit's marker count, not the size of the
// returned page, so `items` stays empty while `corner_count` is the value under
// test.
function cornerList(count: number): CornerList {
  return {
    circuit: {
      circuit_id: 16,
      circuit_name: 'Monza',
      rotation: 0,
      corner_count: count,
      source: 'FastF1_MultiViewer_markers',
      fastf1_version: '3.9.0',
      generated_at: '2022-09-10T13:00:00Z',
      reference_lap: null,
    },
    window_config: {
      algorithm: 'corner-window-v1',
      version: '1',
      source: 'FastF1_MultiViewer_markers',
      approach_m: 60,
      entry_before_marker_m: 20,
      min_speed_pre_marker_m: 30,
      min_speed_post_marker_m: 30,
      exit_after_marker_m: 20,
      max_gap_m: 40,
      min_valid_speed_samples: 4,
    },
    items: [],
    meta: { limit: 50, offset: 0, total: 0, returned: 0 },
  };
}

function sessionAppState() {
  return {
    session: {
      id: 7,
      name: 'Qualifying',
      session_date: null,
      session_start: null,
      lap_count: 6,
      driver_count: 2,
      event: { name: 'Fixture', year: 2099, round_number: 99, location: 'Monza' },
    },
    sessions: [],
    drivers: [],
    laps: [],
    settings,
    updateSettings: mocks.updateSettings,
    resetSettings: mocks.resetSettings,
  };
}

describe('SettingsPage', () => {
  beforeEach(() => {
    mocks.health.mockReset();
    mocks.readiness.mockReset();
    mocks.corners.mockReset();
    mocks.updateSettings.mockReset();
    mocks.resetSettings.mockReset();
    mocks.health.mockResolvedValue(health);
    mocks.readiness.mockResolvedValue(readiness);
    mocks.useApp.mockReturnValue({
      session: null,
      sessions: [],
      drivers: [],
      laps: [],
      settings,
      updateSettings: mocks.updateSettings,
      resetSettings: mocks.resetSettings,
    });
  });

  it('reports the live health and readiness payloads', async () => {
    render(<SettingsPage />);

    expect(await screen.findByText('ApexTrace')).toBeInTheDocument();
    expect(screen.getByText('7 tables present')).toBeInTheDocument();
    expect(screen.getByText('telemetry directory')).toBeInTheDocument();
    expect(screen.getByText('No session loaded.')).toBeInTheDocument();
  });

  it('shows the readiness failure with a retry that re-requests readiness only', async () => {
    mocks.readiness
      .mockRejectedValueOnce(new ApiError('database unavailable', 503))
      .mockResolvedValueOnce(readiness);
    render(<SettingsPage />);

    expect(await screen.findByText('Request failed (HTTP 503)')).toBeInTheDocument();
    expect(screen.getByText('database unavailable')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /retry/i }));

    await waitFor(() => expect(screen.getByText('7 tables present')).toBeInTheDocument());
    expect(mocks.readiness).toHaveBeenCalledTimes(2);
    expect(mocks.health).toHaveBeenCalledTimes(1);
  });

  it('reports the session-specific corner marker count from the API', async () => {
    mocks.corners.mockResolvedValue(cornerList(13));
    mocks.useApp.mockReturnValue(sessionAppState());

    render(<SettingsPage />);

    expect(await screen.findByText('13 markers')).toBeInTheDocument();
    expect(screen.getByText('Session-specific source markers for Monza.')).toBeInTheDocument();
    expect(mocks.corners).toHaveBeenCalledWith(7, expect.any(AbortSignal));
  });

  it('shows the corner row as loading until the marker payload arrives', async () => {
    let resolveCorners: (value: CornerList) => void = () => {};
    mocks.corners.mockReturnValue(
      new Promise<CornerList>((resolve) => {
        resolveCorners = resolve;
      }),
    );
    mocks.useApp.mockReturnValue(sessionAppState());

    render(<SettingsPage />);

    expect(await screen.findByText('Loading')).toBeInTheDocument();
    expect(screen.queryByText('13 markers')).not.toBeInTheDocument();

    await act(async () => {
      resolveCorners(cornerList(13));
    });

    expect(await screen.findByText('13 markers')).toBeInTheDocument();
    expect(screen.queryByText('Loading')).not.toBeInTheDocument();
  });

  it('reports a failed corner request without claiming a marker count', async () => {
    mocks.corners.mockRejectedValue(new ApiError('corner metadata unavailable upstream', 503));
    mocks.useApp.mockReturnValue(sessionAppState());

    render(<SettingsPage />);

    expect(await screen.findByText('Unavailable')).toBeInTheDocument();
    expect(screen.getByText('corner metadata unavailable upstream')).toBeInTheDocument();
    expect(screen.queryByText(/\d+ markers/)).not.toBeInTheDocument();
  });

  it('routes display-setting changes through the shared context', async () => {
    render(<SettingsPage />);

    fireEvent.click(await screen.findByRole('button', { name: 'Imperial · mph, ft' }));
    expect(mocks.updateSettings).toHaveBeenCalledWith({ units: 'imperial' });

    fireEvent.click(screen.getByRole('button', { name: /reset settings/i }));
    expect(mocks.resetSettings).toHaveBeenCalledTimes(1);
  });
});
