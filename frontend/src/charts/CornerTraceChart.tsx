import type { EChartsOption } from 'echarts';
import type { CornerMetrics, TelemetryTrace } from '@/types';
import { EChart } from './EChart';
import { CHART_COLORS, CHART_FONT, axisLabelStyle, splitLineStyle, tooltipBase } from './theme';

interface CornerTraceChartProps {
  reference: TelemetryTrace;
  target: TelemetryTrace;
  referenceCode: string;
  targetCode: string;
  referenceMetrics: CornerMetrics;
  targetMetrics: CornerMetrics;
  cornerDistanceM: number;
  windowStartM: number;
  windowEndM: number;
  animations: boolean;
  height?: number;
}

export function CornerTraceChart({
  reference,
  target,
  referenceCode,
  targetCode,
  referenceMetrics,
  targetMetrics,
  cornerDistanceM,
  windowStartM,
  windowEndM,
  animations,
  height = 230,
}: CornerTraceChartProps) {
  const refSamples = reference.samples.filter(
    (sample) => sample.distanceM >= windowStartM && sample.distanceM <= windowEndM,
  );
  const tgtSamples = target.samples.filter(
    (sample) => sample.distanceM >= windowStartM && sample.distanceM <= windowEndM,
  );
  const allSpeeds = [...refSamples, ...tgtSamples]
    .map((sample) => sample.speedKph)
    .filter((speed): speed is number => speed !== null);
  const maxSpeed = Math.max(...allSpeeds, 120);
  const minSpeed = Math.min(...allSpeeds, 60);

  const markerLines = [
    {
      xAxis: cornerDistanceM,
      lineStyle: { color: '#e2e8f0', type: 'dashed' as const, width: 1 },
      label: {
        formatter: 'Marker',
        position: 'insideEndTop' as const,
        color: '#e2e8f0',
        fontFamily: CHART_FONT,
        fontSize: 9,
      },
    },
    ...(referenceMetrics.brakingPointM !== null
      ? [
          {
            xAxis: referenceMetrics.brakingPointM,
            lineStyle: { color: CHART_COLORS.reference, type: 'dotted' as const, width: 1 },
            label: {
              formatter: `Brake ${referenceCode}`,
              position: 'insideStartTop' as const,
              color: CHART_COLORS.reference,
              fontFamily: CHART_FONT,
              fontSize: 8,
            },
          },
        ]
      : []),
    ...(targetMetrics.brakingPointM !== null
      ? [
          {
            xAxis: targetMetrics.brakingPointM,
            lineStyle: { color: CHART_COLORS.target, type: 'dotted' as const, width: 1 },
            label: {
              formatter: `Brake ${targetCode}`,
              position: 'insideStartBottom' as const,
              color: CHART_COLORS.target,
              fontFamily: CHART_FONT,
              fontSize: 8,
            },
          },
        ]
      : []),
  ];

  const option: EChartsOption = {
    animation: animations,
    animationDuration: 240,
    backgroundColor: 'transparent',
    grid: { left: 58, right: 20, top: 22, bottom: 30 },
    legend: {
      top: 0,
      right: 0,
      itemWidth: 10,
      itemHeight: 2,
      textStyle: { color: '#94a3b8', fontFamily: CHART_FONT, fontSize: 10 },
    },
    tooltip: {
      ...tooltipBase,
      trigger: 'axis',
      axisPointer: { type: 'line', lineStyle: { color: '#475569', type: 'dashed' } },
      formatter: (params: unknown) => {
        const items = (Array.isArray(params) ? params : [params]) as Array<{
          axisValue?: number;
          seriesName?: string;
          value?: [number, number];
          color?: string;
        }>;
        if (items.length === 0) return '';
        const rows = items
          .map(
            (item) =>
              `<div style="display:flex;justify-content:space-between;gap:16px;line-height:1.7"><span><span style="color:${item.color}">●</span> ${item.seriesName}</span><span style="color:#f1f5f9">${Math.round(Number(item.value?.[1]))} km/h</span></div>`,
          )
          .join('');
        return `<div style="min-width:170px"><div style="color:#94a3b8;margin-bottom:3px">${Math.round(Number(items[0].axisValue))} m</div>${rows}</div>`;
      },
    },
    xAxis: {
      type: 'value',
      min: windowStartM,
      max: windowEndM,
      axisLabel: { ...axisLabelStyle, formatter: (value: number) => `${Math.round(value)} m` },
      axisLine: { lineStyle: { color: CHART_COLORS.axis } },
      axisTick: { show: false },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      min: Math.max(0, Math.floor(minSpeed / 20) * 20 - 20),
      max: Math.ceil(maxSpeed / 20) * 20 + 10,
      axisLabel: { ...axisLabelStyle, formatter: (value: number) => `${value}` },
      name: 'Speed (km/h)',
      nameLocation: 'end',
      nameTextStyle: { color: CHART_COLORS.label, fontSize: 9, fontFamily: CHART_FONT },
      splitLine: splitLineStyle,
      axisLine: { show: false },
      axisTick: { show: false },
    },
    series: [
      {
        name: `${referenceCode} · reference`,
        type: 'line',
        showSymbol: false,
        data: refSamples.map((sample) => [sample.distanceM, sample.speedKph] as [number, number | null]),
        lineStyle: { width: 1.8, color: CHART_COLORS.reference },
        itemStyle: { color: CHART_COLORS.reference },
        areaStyle: { color: 'rgba(255,59,48,0.06)' },
        markLine: {
          silent: true,
          symbol: 'none',
          data: markerLines,
        },
      },
      {
        name: `${targetCode} · target`,
        type: 'line',
        showSymbol: false,
        data: tgtSamples.map((sample) => [sample.distanceM, sample.speedKph] as [number, number | null]),
        lineStyle: { width: 1.8, color: CHART_COLORS.target },
        itemStyle: { color: CHART_COLORS.target },
      },
    ],
  };

  return <EChart option={option} height={height} />;
}
