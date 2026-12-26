import React from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Layers,
  Newspaper,
} from 'lucide-react';
import { formatPct } from '../utils/format';

function TrendPill({ value, positive, neutral }) {
  if (neutral) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-[#EFE9DC] dark:bg-[#26221E] px-2.5 py-0.5 text-xs font-medium text-[#5C5449] dark:text-[#BDB4A6]">
        {value}
      </span>
    );
  }
  const isUp = positive;
  return (
    <span
      className={`inline-flex items-center gap-0.5 rounded-full px-2.5 py-0.5 text-xs font-mono font-medium ${
        isUp
          ? 'bg-emerald-100/90 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300'
          : 'bg-rose-100/90 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300'
      }`}
    >
      {isUp ? <ArrowUpRight className="w-3.5 h-3.5" /> : <ArrowDownRight className="w-3.5 h-3.5" />}
      {value}
    </span>
  );
}

export default function KpiCards({ kpis, loading, onFilterAnomalies, onSelectLeadingSector }) {
  if (loading || !kpis) {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[0, 1, 2, 3].map((i) => (
          <div
            key={i}
            className="h-32 rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] p-5 animate-pulse"
          >
            <div className="h-3 w-24 bg-[#EAE2D3] dark:bg-[#2A2622] rounded mb-4" />
            <div className="h-8 w-28 bg-[#EAE2D3] dark:bg-[#2A2622] rounded mb-3" />
            <div className="h-3 w-36 bg-[#EAE2D3] dark:bg-[#2A2622] rounded" />
          </div>
        ))}
      </div>
    );
  }

  const leadingUp = (kpis.leading_sector_5d_pct ?? 0) >= 0;
  const spyUp = (kpis.spy_5d_pct ?? 0) >= 0;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {/* 1. Universe */}
      <div className="rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] p-5 shadow-xs hover:border-[#CFC4B1] dark:hover:border-[#3D3731] transition-all">
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-[#6E6659] dark:text-[#9E9588]">
            Tracked Universe
          </span>
          <div className="p-2 rounded-lg bg-[#EFE9DC] dark:bg-[#24201C] text-[#4C453B] dark:text-[#D1C8B9]">
            <Layers className="w-4 h-4" />
          </div>
        </div>
        <div className="flex items-baseline gap-2.5">
          <span className="text-3xl font-bold font-mono tracking-tight text-[#1E1B18] dark:text-[#F5F1E8]">
            {kpis.tracked_tickers}
          </span>
          <TrendPill neutral value={`${kpis.sector_count} sectors`} />
        </div>
        <p className="mt-2 text-xs text-[#6E6659] dark:text-[#9E9588] flex items-center gap-1.5">
          <span>SPY 5D benchmark:</span>
          <span
            className={`font-mono font-medium ${
              spyUp ? 'text-emerald-700 dark:text-emerald-400' : 'text-rose-700 dark:text-rose-400'
            }`}
          >
            {formatPct(kpis.spy_5d_pct)}
          </span>
        </p>
      </div>

      {/* 2. Recent Anomalies */}
      <button
        type="button"
        onClick={onFilterAnomalies}
        className="text-left rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] p-5 shadow-xs hover:border-amber-400/80 dark:hover:border-amber-600/60 hover:bg-[#FAF7F0] dark:hover:bg-[#1C1916] transition-all cursor-pointer"
      >
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-[#6E6659] dark:text-[#9E9588]">
            5D Statistical Anomalies
          </span>
          <div className="p-2 rounded-lg bg-amber-100/80 dark:bg-amber-950/50 text-amber-700 dark:text-amber-400">
            <AlertTriangle className="w-4 h-4" />
          </div>
        </div>
        <div className="flex items-baseline gap-2.5">
          <span className="text-3xl font-bold font-mono tracking-tight text-[#1E1B18] dark:text-[#F5F1E8]">
            {kpis.unique_anomaly_tickers}
          </span>
          <span className="inline-flex items-center rounded-full bg-amber-100/90 dark:bg-amber-950/60 px-2.5 py-0.5 text-xs font-mono font-medium text-amber-800 dark:text-amber-300">
            {kpis.anomaly_alert_count} alerts
          </span>
        </div>
        <p className="mt-2 text-xs text-[#6E6659] dark:text-[#9E9588]">
          |Z| ≥ 2.0 or Vol ≥ 2× · Click to filter
        </p>
      </button>

      {/* 3. Leading Sector */}
      <button
        type="button"
        onClick={() => kpis.leading_sector_key && onSelectLeadingSector(kpis.leading_sector_key)}
        className="text-left rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] p-5 shadow-xs hover:border-[#CFC4B1] dark:hover:border-[#3D3731] hover:bg-[#FAF7F0] dark:hover:bg-[#1C1916] transition-all cursor-pointer"
      >
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-[#6E6659] dark:text-[#9E9588]">
            Leading Sector (5D)
          </span>
          <div className="p-2 rounded-lg bg-[#EFE9DC] dark:bg-[#24201C] text-[#4C453B] dark:text-[#D1C8B9]">
            <Activity className="w-4 h-4" />
          </div>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="text-lg font-bold tracking-tight text-[#1E1B18] dark:text-[#F5F1E8] truncate">
            {kpis.leading_sector_label}
          </span>
          <TrendPill value={formatPct(kpis.leading_sector_5d_pct)} positive={leadingUp} />
        </div>
        <p className="mt-2.5 text-xs text-[#6E6659] dark:text-[#9E9588]">
          Equal-weighted 5-day sector avg · Click to filter
        </p>
      </button>

      {/* 4. Canonical News */}
      <div className="rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] p-5 shadow-xs hover:border-[#CFC4B1] dark:hover:border-[#3D3731] transition-all">
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-[#6E6659] dark:text-[#9E9588]">
            Canonical News (7D)
          </span>
          <div className="p-2 rounded-lg bg-[#EFE9DC] dark:bg-[#24201C] text-[#4C453B] dark:text-[#D1C8B9]">
            <Newspaper className="w-4 h-4" />
          </div>
        </div>
        <div className="flex items-baseline gap-2.5">
          <span className="text-3xl font-bold font-mono tracking-tight text-[#1E1B18] dark:text-[#F5F1E8]">
            {kpis.canonical_news_7d}
          </span>
          <TrendPill neutral value={`-${kpis.dedup_rate_pct}% deduped`} />
        </div>
        <p className="mt-2 text-xs text-[#6E6659] dark:text-[#9E9588]">
          From {kpis.total_news_7d} embedded articles (cosine ≥ 0.90)
        </p>
      </div>
    </div>
  );
}
