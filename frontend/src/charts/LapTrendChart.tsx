import type { EChartsOption } from 'echarts';
import type { Compound } from '@/types';
import { EChart } from './EChart';
import { CHART_COLORS, CHART_FONT, axisLabelStyle, splitLineStyle, tooltipBase } from './theme';
import { compoundColor, formatLapTime } from '@/utils/format';

export interface LapTrendRow {
  lapNumber: number;
  seconds: number;
  compound: Compound;
  isPitLap: boolean;
  isSelected: boolean;
  isPersonalBest: boolean;
  categoryLabel?: string;
}

interface LapTrendChartProps {
  rows: LapTrendRow[];
  animations: boolean;
  height?: number;
  showCompound?: boolean;
}

export function LapTrendChart({
  rows,
  animations,
  height = 230,
  showCompound = true,
}: LapTrendChartProps) {
  const valid = rows.filter((row) => !row.isPitLap);
  const best = valid.reduce<LapTrendRow | null>(
    (current, row) => (current === null || row.seconds < current.seconds ? row : current),
    null,
  );

  const option: EChartsOption = {
    animation: animations,
    animationDuration: 280,
    backgroundColor: 'transparent',
    grid: { left: 58, right: 20, top: 20, bottom: 28 },
    tooltip: {
      ...tooltipBase,
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: '#475569', type: 'dashed' } },
      formatter: (params: unknown) => {
        const items = (Array.isArray(params) ? params : [params]) as Array<{
          dataIndex?: number;
          value?: number;
        }>;
        const item = items[0];
        const row = rows[item?.dataIndex ?? 0];
        if (!row) return '';
        return `<div style="line-height:1.7"><div style="color:#e2e8f0">${row.categoryLabel ?? `Lap ${row.lapNumber}`}</div><div style="color:#f1f5f9;font-size:12px">${formatLapTime(row.seconds)}</div><div style="color:#94a3b8">${row.compound}${row.isPitLap ? ' · pit lap' : ''}</div></div>`;
      },
    },
    xAxis: {
      type: 'category',
      data: rows.map((row) => row.categoryLabel ?? `L${row.lapNumber}`),
      axisLabel: { ...axisLabelStyle },
      axisLine: { lineStyle: { color: CHART_COLORS.axis } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      scale: true,
      axisLabel: { ...axisLabelStyle, formatter: (value: number) => formatLapTime(value) },
      splitLine: splitLineStyle,
      axisLine: { show: false },
      axisTick: { show: false },
    },
    series: [
      {
        name: 'Lap time',
        type: 'line',
        data: rows.map((row) => ({
          value: row.seconds,
          itemStyle: {
            color: row.isSelected
              ? CHART_COLORS.accent
              : showCompound
                ? compoundColor(row.compound)
                : CHART_COLORS.neutral,
            borderColor: '#0b0d10',
            borderWidth: 2,
          },
          symbolSize: row.isSelected ? 8 : 5,
        })),
        lineStyle: { width: 1.4, color: '#475569' },
        areaStyle: { color: 'rgba(148,163,184,0.08)' },
        symbol: 'circle',
        smooth: false,
        markLine:
          best !== null
            ? {
                silent: true,
                symbol: 'none',
                lineStyle: { color: CHART_COLORS.accent, type: 'dashed', width: 1, opacity: 0.6 },
                label: {
                  formatter: `Best ${formatLapTime(best.seconds)}`,
                  color: CHART_COLORS.reference,
                  fontFamily: CHART_FONT,
                  fontSize: 9,
                  position: 'insideEndTop',
                },
                data: [{ yAxis: best.seconds }],
              }
            : undefined,
      },
    ],
  };

  return <EChart option={option} height={height} />;
}
