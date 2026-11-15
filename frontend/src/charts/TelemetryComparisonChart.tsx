import type { EChartsOption } from 'echarts';
import type { DisplaySettings, TelemetryChannelKey, TelemetryTrace } from '@/types';
import { channelMeta } from './channels';
import { EChart } from './EChart';
import { CHART_COLORS, CHART_FONT, axisLabelStyle, splitLineStyle, tooltipBase } from './theme';

interface TelemetryComparisonChartProps {
  reference: TelemetryTrace;
  target: TelemetryTrace;
  referenceCode: string;
  targetCode: string;
  visibleChannels: TelemetryChannelKey[];
  showReference: boolean;
  showTarget: boolean;
  settings: DisplaySettings;
}

const ROW_HEIGHT = 88;

function channelValue(
  key: TelemetryChannelKey,
  sample: TelemetryTrace['samples'][number],
  units: DisplaySettings['units'],
): number | null {
  switch (key) {
    case 'speed':
      return sample.speedKph === null
        ? null
        : units === 'imperial'
          ? Math.round(sample.speedKph / 1.609344)
          : sample.speedKph;
    case 'throttle':
      return sample.throttlePct;
    case 'brake':
      return sample.brake;
    case 'gear':
      return sample.gear;
    case 'rpm':
      return sample.rpm;
    case 'drs':
      return sample.drs;
    default:
      return null;
  }
}

function formatValue(value: number | string, key: TelemetryChannelKey): string {
  // DRS is returned as a raw FastF1 status code; it is displayed verbatim
  // rather than mapped to an assumed open/closed meaning.
  if (key === 'drs') return String(Math.round(Number(value)));
  if (key === 'brake') return Number(value) > 0 ? 'On' : 'Off';
  if (key === 'gear') return `G${Math.round(Number(value))}`;
  return String(value);
}

export function TelemetryComparisonChart({
  reference,
  target,
  referenceCode,
  targetCode,
  visibleChannels,
  showReference,
  showTarget,
  settings,
}: TelemetryComparisonChartProps) {
  const channels = visibleChannels.length > 0 ? visibleChannels : ['speed' as const];
  const height = channels.length * ROW_HEIGHT + 12;

  if (!showReference && !showTarget) {
    return (
      <div
        className="flex items-center justify-center rounded-md border border-dashed border-line-strong bg-ink-850/40 text-xs text-muted"
        style={{ height }}
      >
        Both drivers are hidden. Enable a driver to display telemetry.
      </div>
    );
  }

  const distanceMax = Math.max(
    reference.samples[reference.samples.length - 1]?.distanceM ?? 0,
    target.samples[target.samples.length - 1]?.distanceM ?? 0,
  );

  const grids = channels.map((_, index) => ({
    left: 64,
    right: 18,
    top: index * ROW_HEIGHT + 6,
    height: ROW_HEIGHT - 26,
  }));

  const xAxes = channels.map((_, index) => ({
    type: 'value' as const,
    gridIndex: index,
    min: 0,
    max: distanceMax,
    axisLine: { lineStyle: { color: CHART_COLORS.axis } },
    axisTick: { show: false },
    splitLine: { show: false },
    axisLabel:
      index === channels.length - 1
        ? { ...axisLabelStyle, formatter: (value: number) => `${Math.round(value / 1000)} km` }
        : { show: false },
    name: index === channels.length - 1 ? 'Distance' : undefined,
    nameLocation: 'middle' as const,
    nameGap: 24,
    nameTextStyle: { color: CHART_COLORS.label, fontSize: 10, fontFamily: CHART_FONT },
  }));

  const yAxes = channels.map((key, index) => {
    const meta = channelMeta(key);
    const domain: [number, number] =
      key === 'speed' && settings.units === 'imperial'
        ? [0, Math.round(meta.domain[1] / 1.609344)]
        : meta.domain;
    return {
      type: 'value' as const,
      gridIndex: index,
      min: domain[0],
      max: domain[1],
      name: key === 'speed' ? `Speed (${settings.units === 'imperial' ? 'mph' : 'km/h'})` : meta.label,
      nameLocation: 'end' as const,
      nameGap: 8,
      nameTextStyle: {
        color: '#94a3b8',
        fontSize: 9,
        fontFamily: CHART_FONT,
        fontWeight: 600 as const,
        align: 'left' as const,
      },
      axisLine: { show: false },
      axisTick: { show: false },
      splitNumber: key === 'gear' || key === 'drs' ? 2 : 3,
      axisLabel: {
        ...axisLabelStyle,
        formatter: key === 'brake' ? (value: number) => (value > 0 ? 'On' : 'Off') : undefined,
      },
      splitLine: splitLineStyle,
    };
  });

  const series = channels.flatMap((key, index) => {
    const meta = channelMeta(key);
    const build = (trace: TelemetryTrace, role: 'reference' | 'target', code: string) => ({
      name: `${meta.label} · ${code}`,
      type: 'line' as const,
      xAxisIndex: index,
      yAxisIndex: index,
      showSymbol: false,
      sampling: 'lttb' as const,
      step: meta.step ? ('end' as const) : (false as const),
      data: trace.samples.map(
        (sample) =>
          [sample.distanceM, channelValue(key, sample, settings.units)] as [number, number | null],
      ),
      lineStyle: {
        width: role === 'reference' ? 1.7 : 1.7,
        color: role === 'reference' ? CHART_COLORS.reference : CHART_COLORS.target,
        type: role === 'target' ? ('solid' as const) : ('solid' as const),
      },
      itemStyle: {
        color: role === 'reference' ? CHART_COLORS.reference : CHART_COLORS.target,
      },
      areaStyle:
        key === 'speed'
          ? {
              opacity: role === 'reference' ? 0.07 : 0.05,
              color: role === 'reference' ? CHART_COLORS.reference : CHART_COLORS.target,
            }
          : undefined,
      emphasis: { focus: 'series' as const },
      z: role === 'target' ? 3 : 2,
    });

    return [
      ...(showReference ? [build(reference, 'reference', referenceCode)] : []),
      ...(showTarget ? [build(target, 'target', targetCode)] : []),
    ];
  });

  const option: EChartsOption = {
    animation: settings.chartAnimations && !settings.reducedMotion,
    animationDuration: 280,
    backgroundColor: 'transparent',
    textStyle: { fontFamily: CHART_FONT, color: '#cbd5e1' },
    grid: grids,
    xAxis: xAxes,
    yAxis: yAxes,
    series,
    axisPointer: {
      link: [{ xAxisIndex: 'all' }],
      lineStyle: { color: '#475569', width: 1, type: 'dashed' },
      label: {
        backgroundColor: CHART_COLORS.tooltipBg,
        borderColor: CHART_COLORS.tooltipBorder,
        borderWidth: 1,
        color: '#e2e8f0',
        fontFamily: CHART_FONT,
        fontSize: 10,
      },
    },
    tooltip: {
      ...tooltipBase,
      trigger: 'axis',
      axisPointer: { type: 'cross' },
      formatter: (params: unknown) => {
        const items = (Array.isArray(params) ? params : [params]) as Array<{
          axisValue?: number | string;
          seriesName?: string;
          value?: unknown;
          color?: string;
        }>;
        if (items.length === 0) return '';
        const distance = items[0].axisValue;
        const rows = items
          .map((item) => {
            const value = Array.isArray(item.value) ? item.value[1] : item.value;
            const channel = channels.find((key) => item.seriesName?.startsWith(channelMeta(key).label));
            const unit = channel ? channelMeta(channel).unit : '';
            return `<div style="display:flex;justify-content:space-between;gap:16px;line-height:1.7">
              <span><span style="color:${item.color}">●</span> ${item.seriesName}</span>
              <span style="color:#f1f5f9">${channel ? formatValue(value as number, channel) : value} <span style="color:#64748b">${unit === 'state' || unit === 'gear' || unit === 'code' || channel === 'brake' ? '' : unit}</span></span>
            </div>`;
          })
          .join('');
        return `<div style="min-width:200px"><div style="margin-bottom:4px;color:#94a3b8">${Math.round(Number(distance))} m</div>${rows}</div>`;
      },
    },
    dataZoom: [
      {
        type: 'inside',
        xAxisIndex: channels.map((_, index) => index),
        filterMode: 'none',
      },
    ],
  };

  return <EChart option={option} height={height} />;
}
