import type { EChartsOption } from 'echarts';
import { EChart } from './EChart';
import { CHART_COLORS, CHART_FONT, axisLabelStyle, splitLineStyle, tooltipBase } from './theme';
import { formatLapTime } from '@/utils/format';

export interface LapTimeBarRow {
  driverId: string;
  code: string;
  teamColor: string;
  seconds: number;
  lapLabel: string;
}

interface LapTimeBarChartProps {
  rows: LapTimeBarRow[];
  referenceDriverId: string;
  targetDriverId: string;
  animations: boolean;
  height?: number;
}

export function LapTimeBarChart({
  rows,
  referenceDriverId,
  targetDriverId,
  animations,
  height,
}: LapTimeBarChartProps) {
  const sorted = [...rows].sort((a, b) => b.seconds - a.seconds);
  const chartHeight = height ?? Math.max(220, sorted.length * 24 + 44);
  const values = sorted.map((row) => row.seconds);
  const min = Math.min(...values) - 0.35;
  const max = Math.max(...values) + 0.45;

  const option: EChartsOption = {
    animation: animations,
    animationDuration: 300,
    backgroundColor: 'transparent',
    grid: { left: 52, right: 78, top: 8, bottom: 26 },
    tooltip: {
      ...tooltipBase,
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (params: unknown) => {
        const items = (Array.isArray(params) ? params : [params]) as Array<{
          name?: string;
          value?: number;
          dataIndex?: number;
        }>;
        const item = items[0];
        if (!item) return '';
        const row = sorted[item.dataIndex ?? 0];
        return `<div style="line-height:1.7"><div style="color:#e2e8f0">${row?.code ?? item.name}</div><div style="color:#94a3b8">${row?.lapLabel ?? ''}</div><div style="color:#f1f5f9;font-size:12px">${formatLapTime(Number(item.value))}</div></div>`;
      },
    },
    xAxis: {
      type: 'value',
      min,
      max,
      axisLabel: { ...axisLabelStyle, formatter: (value: number) => formatLapTime(value) },
      splitLine: splitLineStyle,
      axisLine: { show: false },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'category',
      data: sorted.map((row) => row.code),
      axisLabel: {
        ...axisLabelStyle,
        color: '#cbd5e1',
        fontWeight: 600,
        fontSize: 10,
      },
      axisLine: { show: false },
      axisTick: { show: false },
    },
    series: [
      {
        type: 'bar',
        data: sorted.map((row) => {
          const isReference = row.driverId === referenceDriverId;
          const isTarget = row.driverId === targetDriverId;
          return {
            value: row.seconds,
            itemStyle: {
              color: isReference
                ? CHART_COLORS.reference
                : isTarget
                  ? CHART_COLORS.target
                  : row.teamColor,
              opacity: isReference || isTarget ? 1 : 0.62,
              borderRadius: [0, 2, 2, 0],
            },
          };
        }),
        barWidth: '58%',
        label: {
          show: true,
          position: 'right',
          distance: 6,
          color: '#94a3b8',
          fontFamily: CHART_FONT,
          fontSize: 9,
          formatter: (params: unknown) => {
            const item = params as { value?: number };
            return formatLapTime(Number(item.value));
          },
        },
      },
    ],
  };

  return <EChart option={option} height={chartHeight} />;
}
