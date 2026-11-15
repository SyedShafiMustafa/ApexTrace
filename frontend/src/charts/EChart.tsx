import ReactEChartsCore from 'echarts-for-react/lib/core';
import type { EChartsOption } from 'echarts';
import { useEffect, useRef } from 'react';
import { echarts } from './echarts';

interface EChartProps {
  option: EChartsOption;
  height: number;
  className?: string;
  notMerge?: boolean;
}

export function EChart({ option, height, className, notMerge = false }: EChartProps) {
  const chartRef = useRef<InstanceType<typeof ReactEChartsCore> | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return undefined;
    const resize = () => chartRef.current?.getEchartsInstance().resize();

    // A background tab defers the first paint, leaving the chart unrendered.
    // Resize once the frame is available and again when the tab becomes visible.
    const frame = requestAnimationFrame(resize);
    const onVisibilityChange = () => {
      if (!document.hidden) resize();
    };
    document.addEventListener('visibilitychange', onVisibilityChange);

    const observer =
      typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => resize());
    observer?.observe(container);

    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener('visibilitychange', onVisibilityChange);
      observer?.disconnect();
    };
  }, []);

  return (
    <div ref={containerRef} className={className} style={{ height }}>
      <ReactEChartsCore
        ref={chartRef}
        echarts={echarts}
        option={option}
        notMerge={notMerge}
        lazyUpdate
        style={{ height: '100%', width: '100%' }}
        opts={{ renderer: 'canvas' }}
      />
    </div>
  );
}
