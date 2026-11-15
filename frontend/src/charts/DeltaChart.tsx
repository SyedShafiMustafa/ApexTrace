import type { EChartsOption } from 'echarts';
import type { ComparisonResult } from '@/types';
import { EChart } from './EChart';
import { CHART_COLORS, CHART_FONT, axisLabelStyle, splitLineStyle, tooltipBase } from './theme';
import { formatDelta } from '@/utils/format';

interface DeltaChartProps {
  comparison: ComparisonResult;
  referenceCode: string;
  targetCode: string;
  animations: boolean;
  height?: number;
}

export function DeltaChart({
  comparison,
  referenceCode,
  targetCode,
  animations,
  height = 170,
}: DeltaChartProps) {
  const option: EChartsOption = {
    animation: animations,
    animationDuration: 260,
    backgroundColor: 'transparent',
    grid: { left: 58, right: 18, top: 14, bottom: 28 },
    tooltip: {
      ...tooltipBase,
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: '#475569', type: 'dashed' } },
      formatter: (params: unknown) => {
        const items = (Array.isArray(params) ? params : [params]) as Array<{
          axisValue?: number;
          value?: [number, number];
        }>;
        const item = items[0];
        if (!item) return '';
        return `<div style="line-height:1.7"><div style="color:#94a3b8">${Math.round(Number(item.axisValue))} m</div><div style="color:#f1f5f9;font-size:12px">${formatDelta(Number(item.value?.[1]))} s</div></div>`;
      },
    },
    xAxis: {
      type: 'value',
      min: 0,
      max: comparison.deltaSeries[comparison.deltaSeries.length - 1]?.distanceM ?? 0,
      axisLabel: { ...axisLabelStyle, formatter: (value: number) => `${Math.round(value / 1000)} km` },
      splitLine: { show: false },
      axisLine: { lineStyle: { color: CHART_COLORS.axis } },
      axisTick: { show: false },
      name: 'Distance',
      nameLocation: 'middle',
      nameGap: 22,
      nameTextStyle: { color: CHART_COLORS.label, fontSize: 9, fontFamily: CHART_FONT },
    },
    yAxis: {
      type: 'value',
      axisLabel: { ...axisLabelStyle, formatter: (value: number) => `${value > 0 ? '+' : ''}${value.toFixed(1)}` },
      splitLine: splitLineStyle,
      axisLine: { show: false },
      axisTick: { show: false },
      name: 'Delta (s)',
      nameLocation: 'end',
      nameTextStyle: { color: CHART_COLORS.label, fontSize: 9, fontFamily: CHART_FONT },
    },
    series: [
      {
        name: `Delta ${targetCode} vs ${referenceCode}`,
        type: 'line',
        showSymbol: false,
        sampling: 'lttb',
        data: comparison.deltaSeries.map((point) => [point.distanceM, point.deltaSeconds]),
        lineStyle: { width: 1.8, color: '#e2e8f0' },
        itemStyle: { color: '#e2e8f0' },
        areaStyle: { color: 'rgba(148,163,184,0.12)' },
        markLine: {
          silent: true,
          symbol: 'none',
          label: { show: false },
          lineStyle: { color: '#475569', type: 'dashed', width: 1 },
          data: [{ yAxis: 0 }],
        },
      },
    ],
  };

  return <EChart option={option} height={height} />;
}
