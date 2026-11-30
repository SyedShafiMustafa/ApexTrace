import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { TelemetryComparisonChart } from './TelemetryComparisonChart';
import type { DisplaySettings, TelemetryTrace } from '@/types';

const { captureOption } = vi.hoisted(() => ({ captureOption: vi.fn() }));

vi.mock('./EChart', () => ({
  EChart: (props: { option: unknown; height: number }) => {
    captureOption(props.option);
    return <div data-testid="chart" data-height={props.height} />;
  },
}));

interface CapturedSeries {
  name: string;
  step?: string | boolean;
  data: Array<[number, number | null]>;
  areaStyle?: unknown;
}

interface CapturedOption {
  series: CapturedSeries[];
  grid: unknown[];
  xAxis: Array<{ max?: number; axisLabel?: { formatter?: (value: number) => string } }>;
  yAxis: Array<{ name?: string; max?: number }>;
  tooltip?: { formatter?: (params: unknown) => string };
}

const settings: DisplaySettings = {
  showSourceBadges: true,
  compactTables: false,
  units: 'metric',
  chartAnimations: false,
  reducedMotion: true,
};

const trace: TelemetryTrace = {
  lapId: 1,
  driverId: '16',
  sampleIntervalM: 5,
  samples: [
    { distanceM: 0, speedKph: 100, throttlePct: 20, brake: 0, gear: 3, rpm: 8000, drs: 8 },
    { distanceM: 5, speedKph: 110, throttlePct: 80, brake: 1, gear: 4, rpm: 9000, drs: 14 },
  ],
};

function lastOption(): CapturedOption {
  const option = captureOption.mock.lastCall?.[0];
  if (!option) throw new Error('EChart was not given an option');
  return option as CapturedOption;
}

function renderChart(overrides: Partial<Parameters<typeof TelemetryComparisonChart>[0]> = {}) {
  return render(
    <TelemetryComparisonChart
      reference={trace}
      target={{ ...trace, lapId: 2, driverId: '1' }}
      referenceCode="LEC"
      targetCode="VER"
      visibleChannels={['speed', 'brake']}
      showReference
      showTarget
      settings={settings}
      {...overrides}
    />,
  );
}

describe('TelemetryComparisonChart', () => {
  it('emits one series per visible channel and driver', () => {
    captureOption.mockClear();
    renderChart();

    const names = lastOption().series.map((series) => series.name);
    expect(names).toEqual([
      'Speed · LEC',
      'Speed · VER',
      'Brake · LEC',
      'Brake · VER',
    ]);
  });

  it('plots channel samples against distance and keeps discrete channels stepped', () => {
    captureOption.mockClear();
    renderChart();

    const [speed, , brake] = lastOption().series;
    expect(speed.data).toEqual([
      [0, 100],
      [5, 110],
    ]);
    expect(speed.step).toBe(false);
    expect(brake.data).toEqual([
      [0, 0],
      [5, 1],
    ]);
    expect(brake.step).toBe('end');
  });

  it('converts displayed speed to mph without changing the API values', () => {
    captureOption.mockClear();
    renderChart({ settings: { ...settings, units: 'imperial' } });

    expect(lastOption().series[0].data).toEqual([
      [0, 62],
      [5, 68],
    ]);
    expect(lastOption().yAxis[0].name).toBe('Speed (mph)');
    expect(trace.samples[0].speedKph).toBe(100);
  });

  it('scales the shared distance axis to the longest trace and formats the tip', () => {
    captureOption.mockClear();
    renderChart();

    const option = lastOption();
    expect(option.grid).toHaveLength(2);
    expect(option.xAxis[1].max).toBe(5);
    expect(option.xAxis[1].axisLabel?.formatter?.(1500)).toBe('2 km');

    const tooltip = option.tooltip?.formatter?.([
      { axisValue: 120, seriesName: 'Speed · LEC', value: [120, 180], color: '#ff3b30' },
    ]);
    expect(tooltip).toContain('120 m');
    expect(tooltip).toContain('180');
    expect(tooltip).toContain('Speed · LEC');
  });

  it('explains the empty state when both drivers are hidden', () => {
    captureOption.mockClear();
    renderChart({ showReference: false, showTarget: false });

    expect(captureOption).not.toHaveBeenCalled();
    expect(
      screen.getByText('Both drivers are hidden. Enable a driver to display telemetry.'),
    ).toBeInTheDocument();
  });
});
