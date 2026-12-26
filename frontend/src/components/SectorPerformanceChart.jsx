import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import { formatPct } from '../utils/format';

export default function SectorPerformanceChart({
  sectorSummary,
  activeSector,
  onToggleSector,
  loading,
  isDark,
}) {
  const ordered = useMemo(() => [...(sectorSummary || [])].reverse(), [sectorSummary]);

  const option = useMemo(() => {
    const textColor = isDark ? '#A89F91' : '#5E564B';
    const splitLineColor = isDark ? '#26221E' : '#EAE3D5';
    const tooltipBg = isDark ? 'rgba(23, 21, 19, 0.96)' : 'rgba(252, 251, 247, 0.97)';
    const tooltipBorder = isDark ? '#3A342E' : '#DDD4C3';
    const tooltipText = isDark ? '#F5F1E8' : '#1E1B18';

    return {
      animationDuration: 350,
      textStyle: { fontFamily: 'DM Sans, sans-serif' },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: tooltipBg,
        borderColor: tooltipBorder,
        borderWidth: 1,
        textStyle: { color: tooltipText, fontSize: 12 },
        formatter: (params) => {
          const item = ordered[params?.[0]?.dataIndex];
          if (!item) return '';
          return `
            <div style="font-weight:600;margin-bottom:6px;">${item.label} (${item.count} tickers)</div>
            <div style="display:flex;justify-content:space-between;gap:16px;">
              <span>5D Avg Return</span>
              <span style="font-family:JetBrains Mono,monospace;font-weight:600;">${formatPct(item.avg_return_5d_pct)}</span>
            </div>
            <div style="display:flex;justify-content:space-between;gap:16px;margin-top:3px;">
              <span>1D Avg Return</span>
              <span style="font-family:JetBrains Mono,monospace;">${formatPct(item.avg_daily_return_pct)}</span>
            </div>
            <div style="display:flex;justify-content:space-between;gap:16px;margin-top:3px;">
              <span>Top Mover (5D)</span>
              <span style="font-family:JetBrains Mono,monospace;">${item.top_ticker} (${formatPct(item.top_ticker_5d_pct)})</span>
            </div>
            <div style="display:flex;justify-content:space-between;gap:16px;margin-top:3px;">
              <span>Anomalies (5D)</span>
              <span style="font-family:JetBrains Mono,monospace;">${item.anomaly_count}</span>
            </div>
          `;
        },
      },
      grid: { left: 155, right: 56, top: 14, bottom: 28 },
      xAxis: {
        type: 'value',
        axisLabel: {
          color: textColor,
          fontSize: 11,
          fontFamily: 'JetBrains Mono, monospace',
          formatter: (v) => `${v > 0 ? '+' : ''}${v}%`,
        },
        splitLine: { lineStyle: { color: splitLineColor, type: 'dashed' } },
      },
      yAxis: {
        type: 'category',
        data: ordered.map((s) => s.label),
        axisLine: { lineStyle: { color: splitLineColor } },
        axisTick: { show: false },
        axisLabel: { color: textColor, fontSize: 12, fontWeight: 500 },
      },
      series: [
        {
          name: '5D Avg Return',
          type: 'bar',
          barMaxWidth: 22,
          data: ordered.map((s) => {
            const isSelected = activeSector === s.sector;
            const isPos = s.avg_return_5d_pct >= 0;
            const baseColor = isPos ? '#10b981' : '#f43f5e';
            return {
              value: s.avg_return_5d_pct,
              itemStyle: {
                color: baseColor,
                opacity: activeSector && !isSelected ? 0.35 : 0.9,
                borderRadius: isPos ? [0, 6, 6, 0] : [6, 0, 0, 6],
                borderWidth: isSelected ? 2 : 0,
                borderColor: '#2563eb',
              },
            };
          }),
          label: {
            show: true,
            position: 'right',
            distance: 8,
            color: textColor,
            fontSize: 11,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: (p) => formatPct(p.value),
          },
        },
      ],
    };
  }, [ordered, activeSector, isDark]);

  const onEvents = useMemo(
    () => ({
      click: (params) => {
        const clicked = ordered[params.dataIndex];
        if (clicked) {
          onToggleSector(clicked.sector);
        }
      },
    }),
    [ordered, onToggleSector]
  );

  return (
    <div className="rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] p-5 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <h2 className="text-base font-bold text-[#1E1B18] dark:text-[#F5F1E8] tracking-tight">
            Sector Rotation (5-Day Equal-Weighted Return)
          </h2>
          <p className="text-xs text-[#6E6659] dark:text-[#9E9588] mt-0.5">
            Click any sector bar to filter the equity screener below
          </p>
        </div>
        {activeSector && (
          <button
            type="button"
            onClick={() => onToggleSector('')}
            className="text-xs font-medium text-blue-600 dark:text-blue-400 hover:underline cursor-pointer"
          >
            Clear sector filter
          </button>
        )}
      </div>

      {loading ? (
        <div className="h-[240px] rounded-lg bg-[#F4EFE4]/70 dark:bg-[#201D1A] animate-pulse" />
      ) : (
        <ReactECharts
          option={option}
          onEvents={onEvents}
          style={{ height: '240px', width: '100%' }}
          notMerge
          lazyUpdate
        />
      )}
    </div>
  );
}
