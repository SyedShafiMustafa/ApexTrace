import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Corner, CornerList } from '@/api/types';
import type { DisplaySettings } from '@/types';
import { CornersPage } from './CornersPage';

const mocks = vi.hoisted(() => ({
  corners: vi.fn(),
  useApp: vi.fn(),
  selectCorner: vi.fn(),
}));

vi.mock('@/api/endpoints', () => ({ api: { corners: mocks.corners } }));
vi.mock('@/context/AppContext', () => ({ useApp: mocks.useApp }));
vi.mock('@/charts/CornerTraceChart', () => ({
  CornerTraceChart: () => <div data-testid="corner-trace-chart" />,
}));

const settings: DisplaySettings = {
  showSourceBadges: true,
  compactTables: false,
  units: 'metric',
  chartAnimations: false,
  reducedMotion: true,
};

function corner(number: number, letter: string, label: string, x: number, y: number): Corner {
  return {
    number,
    letter,
    label,
    source_index: number - 1,
    marker_distance_m: number * 100,
    coordinate: { x, y },
    angle: 45,
    window: {
      algorithm: 'corner-window-v1',
      version: '1',
      marker_distance_m: number * 100,
      entry_distance_m: number * 100 - 20,
      exit_distance_m: number * 100 + 20,
      min_speed_window: { start_m: number * 100 - 30, end_m: number * 100 + 30 },
      braking_search_window: { start_m: number * 100 - 60, end_m: number * 100 },
      max_gap_m: 40,
      min_valid_speed_samples: 4,
      wraps_start_finish: false,
      lap_length_m: 6000,
      wrapped_entry_distance_m: null,
      wrapped_exit_distance_m: null,
    },
  };
}

const cornersResponse: CornerList = {
  circuit: {
    circuit_id: 16,
    circuit_name: 'Monza',
    rotation: 0,
    corner_count: 2,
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
  items: [corner(1, 'A', '1A', 10, 20), corner(2, '', '2', 30, 40)],
  meta: { limit: 200, offset: 0, total: 2, returned: 2 },
};

function appState(cornerNumber: number, cornerLetter: string) {
  return {
    session: { id: 7, name: 'Qualifying' },
    sessionId: 7,
    drivers: [],
    settings,
    loading: false,
    error: null,
    reload: vi.fn(),
    cornerNumber,
    cornerLetter,
    referenceLap: null,
    targetLap: null,
    referenceDriver: null,
    targetDriver: null,
    referenceDriverId: null,
    targetDriverId: null,
    selectCorner: mocks.selectCorner,
    selectReferenceDriver: vi.fn(),
    selectTargetDriver: vi.fn(),
  };
}

describe('CornersPage marker table', () => {
  beforeEach(() => {
    mocks.corners.mockReset();
    mocks.selectCorner.mockReset();
    mocks.useApp.mockReset();
    mocks.corners.mockResolvedValue(cornersResponse);
    mocks.useApp.mockReturnValue(appState(1, 'A'));
  });

  it('selects a marker from a click anywhere in the row', async () => {
    const user = userEvent.setup();
    render(<CornersPage />);

    expect(await screen.findByText('10, 20')).toBeInTheDocument();
    expect(mocks.corners).toHaveBeenCalledWith(7, expect.any(AbortSignal));

    await user.click(screen.getByText('30, 40'));

    expect(mocks.selectCorner).toHaveBeenCalledTimes(1);
    expect(mocks.selectCorner).toHaveBeenCalledWith(2, '');
  });

  it('selects a marker with the keyboard without firing the row handler twice', async () => {
    const user = userEvent.setup();
    render(<CornersPage />);

    const markerButton = await screen.findByRole('button', { name: 'T2' });
    markerButton.focus();
    await user.keyboard('{Enter}');

    expect(mocks.selectCorner).toHaveBeenCalledTimes(1);
    expect(mocks.selectCorner).toHaveBeenCalledWith(2, '');
  });

  it('exposes the current selection through aria-pressed and updates it', async () => {
    const { rerender } = render(<CornersPage />);

    const firstMarker = await screen.findByRole('button', { name: 'T1A' });
    expect(firstMarker).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'T2' })).toHaveAttribute('aria-pressed', 'false');

    mocks.useApp.mockReturnValue(appState(2, ''));
    rerender(<CornersPage />);

    await waitFor(() => expect(screen.getByRole('button', { name: 'T2' })).toHaveAttribute('aria-pressed', 'true'));
    expect(screen.getByRole('button', { name: 'T1A' })).toHaveAttribute('aria-pressed', 'false');
  });
});
