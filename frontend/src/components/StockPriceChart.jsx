import React, { useMemo, useState, useRef, useEffect } from 'react';
import ReactECharts from 'echarts-for-react';
import { ChevronDown, Search, TrendingUp } from 'lucide-react';
import { formatDate, formatPct, formatShortDate, formatUsd } from '../utils/format';

const WINDOWS = [
  { label: '7D', value: 7 },
  { label: '30D', value: 30 },
  { label: '90D', value: 90 },
];

export default function StockPriceChart({
  stocks,
  selectedTicker,
  onSelectTicker,
  detail,
  loading,
  windowDays,
  onChangeWindow,
  isDark,
}) {
  const [chartMode, setChartMode] = useState('price'); // 'price' | 'relative'
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [tickerQuery, setTickerQuery] = useState('');
  const dropdownRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const filteredTickers = useMemo(() => {
    const q = tickerQuery.trim().toLowerCase();
    if (!q) return stocks;
    return stocks.filter(
      (s) => s.ticker.toLowerCase().includes(q) || s.sector_label.toLowerCase().includes(q)
    );
  }, [stocks, tickerQuery]);

  const option = useMemo(() => {
    const seriesData = detail?.series || [];
    const dates = seriesData.map((d) => formatShortDate(d.date));
    const fullDates = seriesData.map((d) => formatDate(d.date));

    const textColor = isDark ? '#A89F91' : '#6E6659';
    const splitLineColor = isDark ? '#26221E' : '#EAE3D5';
    const tooltipBg = isDark ? 'rgba(23, 21, 19, 0.96)' : 'rgba(252, 251, 247, 0.97)';
    const tooltipBorder = isDark ? '#3A342E' : '#DDD4C3';
    const tooltipText = isDark ? '#F5F1E8' : '#1E1B18';

    if (chartMode === 'relative') {
      return {
        animationDuration: 350,
        color: ['#2563eb', '#a8a29e'],
        textStyle: { fontFamily: 'DM Sans, sans-serif' },
        tooltip: {
          trigger: 'axis',
          backgroundColor: tooltipBg,
          borderColor: tooltipBorder,
          borderWidth: 1,
          textStyle: { color: tooltipText, fontSize: 12 },
          formatter: (params) => {
            if (!params?.length) return '';
            const idx = params[0].dataIndex;
            const rows = params
              .map(
                (p) =>
                  `<div style="display:flex;justify-content:space-between;gap:16px;margin-top:4px;">
                    <span>${p.marker}${p.seriesName}</span>
                    <span style="font-family:JetBrains Mono,monospace;font-weight:600;">${formatPct(p.value)}</span>
                  </div>`
              )
              .join('');
            return `<div style="font-weight:600;margin-bottom:4px;">${fullDates[idx]}</div>${rows}`;
          },
        },
        legend: {
          top: 0,
          right: 8,
          textStyle: { color: textColor, fontSize: 12 },
        },
        grid: { left: 56, right: 24, top: 36, bottom: 32 },
        xAxis: {
          type: 'category',
          data: dates,
          axisLine: { lineStyle: { color: splitLineColor } },
          axisLabel: { color: textColor, fontSize: 11, fontFamily: 'JetBrains Mono, monospace' },
        },
        yAxis: {
          type: 'value',
          axisLabel: {
            color: textColor,
            fontSize: 11,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: (v) => `${v > 0 ? '+' : ''}${v}%`,
          },
          splitLine: { lineStyle: { color: splitLineColor, type: 'dashed' } },
        },
        series: [
          {
            name: `${detail?.ticker || selectedTicker} Return`,
            type: 'line',
            smooth: 0.2,
            symbolSize: 5,
            lineStyle: { width: 2.5, color: '#2563eb' },
            areaStyle: {
              color: {
                type: 'linear',
                x: 0,
                y: 0,
                x2: 0,
                y2: 1,
                colorStops: [
                  { offset: 0, color: 'rgba(37, 99, 235, 0.18)' },
                  { offset: 1, color: 'rgba(37, 99, 235, 0.01)' },
                ],
              },
            },
            data: seriesData.map((d) => d.cum_return_pct),
          },
          {
            name: 'SPY Benchmark',
            type: 'line',
            smooth: 0.2,
            symbol: 'none',
            lineStyle: { width: 1.8, type: 'dashed', color: isDark ? '#9E9588' : '#78716C' },
            data: seriesData.map((d) => d.spy_cum_return_pct),
          },
        ],
      };
    }

    // Default: Price Line + 20D Volume Ratio Bars
    return {
      animationDuration: 350,
      color: ['#2563eb', '#d97706'],
      textStyle: { fontFamily: 'DM Sans, sans-serif' },
      tooltip: {
        trigger: 'axis',
        backgroundColor: tooltipBg,
        borderColor: tooltipBorder,
        borderWidth: 1,
        textStyle: { color: tooltipText, fontSize: 12 },
        formatter: (params) => {
          if (!params?.length) return '';
          const idx = params[0].dataIndex;
          const pt = seriesData[idx];
          if (!pt) return '';
          const retColor = pt.daily_return_pct >= 0 ? '#059669' : '#e11d48';
          return `
            <div style="font-weight:600;margin-bottom:6px;">${fullDates[idx]}</div>
            <div style="display:flex;justify-content:space-between;gap:18px;">
              <span>Close</span>
              <span style="font-family:JetBrains Mono,monospace;font-weight:600;">${formatUsd(pt.close_usd)}</span>
            </div>
            <div style="display:flex;justify-content:space-between;gap:18px;margin-top:3px;">
              <span>1D Return</span>
              <span style="font-family:JetBrains Mono,monospace;font-weight:600;color:${retColor};">${formatPct(pt.daily_return_pct)}</span>
            </div>
            <div style="display:flex;justify-content:space-between;gap:18px;margin-top:3px;">
              <span>20D Vol Ratio</span>
              <span style="font-family:JetBrains Mono,monospace;font-weight:600;">${pt.volume_ratio_20d.toFixed(2)}×</span>
            </div>
            <div style="display:flex;justify-content:space-between;gap:18px;margin-top:3px;">
              <span>20D Z-Score</span>
              <span style="font-family:JetBrains Mono,monospace;font-weight:600;">${pt.return_zscore_20d > 0 ? '+' : ''}${pt.return_zscore_20d.toFixed(2)}σ</span>
            </div>
          `;
        },
      },
      legend: {
        top: 0,
        right: 8,
        textStyle: { color: textColor, fontSize: 12 },
      },
      grid: { left: 64, right: 56, top: 36, bottom: 32 },
      xAxis: {
        type: 'category',
        data: dates,
        axisLine: { lineStyle: { color: splitLineColor } },
        axisLabel: { color: textColor, fontSize: 11, fontFamily: 'JetBrains Mono, monospace' },
      },
      yAxis: [
        {
          type: 'value',
          scale: true,
          axisLabel: {
            color: textColor,
            fontSize: 11,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: (v) => `$${v}`,
          },
          splitLine: { lineStyle: { color: splitLineColor, type: 'dashed' } },
        },
        {
          type: 'value',
          min: 0,
          max: (val) => Math.max(2.5, Math.ceil(val.max * 1.3)),
          axisLabel: {
            color: textColor,
            fontSize: 11,
            fontFamily: 'JetBrains Mono, monospace',
            formatter: (v) => `${v}×`,
          },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: 'Close Price (USD)',
          type: 'line',
          yAxisIndex: 0,
          smooth: 0.2,
          symbolSize: 5,
          lineStyle: { width: 2.5, color: '#2563eb' },
          areaStyle: {
            color: {
              type: 'linear',
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: 'rgba(37, 99, 235, 0.16)' },
                { offset: 1, color: 'rgba(37, 99, 235, 0.01)' },
              ],
            },
          },
          data: seriesData.map((d) => d.close_usd),
        },
        {
          name: '20D Vol Ratio',
          type: 'bar',
          yAxisIndex: 1,
          barMaxWidth: 16,
          itemStyle: {
            borderRadius: [4, 4, 0, 0],
            color: (params) => {
              const val = params.value ?? 0;
              if (val >= 2.0) return 'rgba(217, 119, 6, 0.72)';
              return isDark ? 'rgba(168, 159, 145, 0.25)' : 'rgba(138, 126, 108, 0.24)';
            },
          },
          data: seriesData.map((d) => d.volume_ratio_20d),
        },
      ],
    };
  }, [detail, chartMode, isDark, selectedTicker]);

  const summary = detail?.summary;
  const periodUp = (summary?.period_return_pct ?? 0) >= 0;

  return (
    <div className="rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] p-5 shadow-xs">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 mb-4">
        <div className="flex flex-wrap items-center gap-3">
          {/* Ticker Selector Dropdown (z-30 so it floats cleanly above everything) */}
          <div className="relative z-30" ref={dropdownRef}>
            <button
              type="button"
              onClick={() => setDropdownOpen((o) => !o)}
              className="inline-flex items-center gap-2 rounded-lg bg-[#F4EFE4] dark:bg-[#221F1B] hover:bg-[#EAE3D4] dark:hover:bg-[#2C2823] border border-[#DDD4C4] dark:border-[#342F2A] px-3 py-1.5 text-sm font-semibold text-[#1E1B18] dark:text-[#F5F1E8] transition-colors cursor-pointer"
            >
              <TrendingUp className="w-4 h-4 text-blue-600 dark:text-blue-400" />
              <span className="font-mono">{selectedTicker}</span>
              <ChevronDown className="w-4 h-4 text-[#6E6659] dark:text-[#9E9588]" />
            </button>

            {dropdownOpen && (
              <div className="absolute left-0 mt-2 w-64 rounded-xl bg-[#FCFBF7] dark:bg-[#1B1815] border border-[#DDD4C4] dark:border-[#332E29] shadow-xl overflow-hidden z-30">
                <div className="p-2 border-b border-[#EAE3D5] dark:border-[#2B2723] flex items-center gap-2">
                  <Search className="w-3.5 h-3.5 text-[#6E6659]" />
                  <input
                    type="text"
                    value={tickerQuery}
                    onChange={(e) => setTickerQuery(e.target.value)}
                    placeholder="Filter ticker or sector..."
                    className="w-full bg-transparent text-xs text-[#1E1B18] dark:text-[#F5F1E8] focus:outline-none placeholder-[#8C8375]"
                  />
                </div>
                <div className="max-h-60 overflow-y-auto py-1">
                  {filteredTickers.map((s) => (
                    <button
                      key={s.ticker}
                      type="button"
                      onClick={() => {
                        onSelectTicker(s.ticker);
                        setDropdownOpen(false);
                        setTickerQuery('');
                      }}
                      className={`w-full px-3 py-2 text-left text-xs flex items-center justify-between hover:bg-[#F3EDE0] dark:hover:bg-[#25211D] transition-colors cursor-pointer ${
                        s.ticker === selectedTicker
                          ? 'bg-blue-50/90 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 font-semibold'
                          : 'text-[#1E1B18] dark:text-[#E7E1D7]'
                      }`}
                    >
                      <span className="font-mono font-semibold">{s.ticker}</span>
                      <span className="text-[11px] text-[#6E6659] dark:text-[#9E9588] truncate max-w-[130px]">
                        {s.sector_label}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold text-[#1E1B18] dark:text-[#F5F1E8] tracking-tight">
                {detail?.sector_label || 'Price & Volume Dynamics'}
              </h2>
              {summary && (
                <span className="font-mono text-sm font-semibold text-[#1E1B18] dark:text-[#F5F1E8]">
                  {formatUsd(summary.latest_close_usd)}
                </span>
              )}
              {summary && (
                <span
                  className={`font-mono text-xs font-semibold px-2 py-0.5 rounded-full ${
                    periodUp
                      ? 'bg-emerald-100/90 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300'
                      : 'bg-rose-100/90 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300'
                  }`}
                >
                  {formatPct(summary.period_return_pct)} ({windowDays}D)
                </span>
              )}
            </div>
            <p className="text-xs text-[#6E6659] dark:text-[#9E9588] mt-0.5">
              Amber volume bars mark ≥ 2.0× 20-day average turnover
            </p>
          </div>
        </div>

        {/* Mode & Window Controls */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg bg-[#EFE9DC] dark:bg-[#221F1B] p-1">
            {[
              { id: 'price', label: 'Price & Vol' },
              { id: 'relative', label: 'vs SPY' },
            ].map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setChartMode(m.id)}
                className={`px-3 py-1 rounded-md text-xs font-medium transition-all cursor-pointer ${
                  chartMode === m.id
                    ? 'bg-[#FCFBF7] dark:bg-[#171513] text-blue-600 dark:text-blue-400 shadow-xs'
                    : 'text-[#6E6659] dark:text-[#9E9588] hover:text-[#1E1B18] dark:hover:text-[#F5F1E8]'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          <div className="inline-flex rounded-lg bg-[#EFE9DC] dark:bg-[#221F1B] p-1">
            {WINDOWS.map((w) => (
              <button
                key={w.value}
                type="button"
                disabled={loading}
                onClick={() => onChangeWindow(w.value)}
                className={`px-2.5 py-1 rounded-md text-xs font-mono font-medium transition-all cursor-pointer disabled:opacity-50 ${
                  windowDays === w.value
                    ? 'bg-[#FCFBF7] dark:bg-[#171513] text-blue-600 dark:text-blue-400 shadow-xs'
                    : 'text-[#6E6659] dark:text-[#9E9588] hover:text-[#1E1B18] dark:hover:text-[#F5F1E8]'
                }`}
              >
                {w.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {loading ? (
        <div className="h-[320px] rounded-lg bg-[#F4EFE4]/70 dark:bg-[#201D1A] animate-pulse" />
      ) : (
        <ReactECharts
          option={option}
          style={{ height: '320px', width: '100%' }}
          notMerge
          lazyUpdate
        />
      )}
    </div>
  );
}
