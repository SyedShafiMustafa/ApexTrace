import type { EChartsOption } from 'echarts';

export const CHART_COLORS = {
  reference: '#ff3b30',
  target: '#3b82f6',
  third: '#22c55e',
  neutral: '#64748b',
  grid: '#1c222b',
  axis: '#2b333f',
  label: '#8b93a1',
  tooltipBg: '#0e1116',
  tooltipBorder: '#2b333f',
  accent: '#e10600',
};

export const CHART_FONT = "'JetBrains Mono', 'Cascadia Code', Consolas, monospace";

export const axisLabelStyle = {
  color: CHART_COLORS.label,
  fontFamily: CHART_FONT,
  fontSize: 10,
} as const;

export const splitLineStyle = {
  lineStyle: {
    color: CHART_COLORS.grid,
    type: 'dashed' as const,
  },
};

export const tooltipBase: NonNullable<EChartsOption['tooltip']> = {
  backgroundColor: CHART_COLORS.tooltipBg,
  borderColor: CHART_COLORS.tooltipBorder,
  borderWidth: 1,
  padding: [8, 10],
  textStyle: {
    color: '#e2e8f0',
    fontFamily: CHART_FONT,
    fontSize: 11,
  },
  extraCssText: 'box-shadow: 0 10px 30px rgba(0,0,0,0.45); border-radius: 4px;',
};

export function chartGrid(top: number, height: number, left = 56, right = 18) {
  return { left, right, top, height, containLabel: false };
}
