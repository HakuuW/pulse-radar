import React from 'react';
import {
  AlertTriangle,
  ExternalLink,
  Newspaper,
  Sparkles,
  Users,
  X,
} from 'lucide-react';
import { formatDate, formatPct, formatUsd, formatVolume } from '../utils/format';

export default function StockDetailPanel({
  detail,
  stockRow,
  loading,
  onClose,
  onSelectPeer,
  onAskAi,
}) {
  const summary = detail?.summary;

  return (
    <div className="rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] shadow-sm flex flex-col overflow-hidden h-fit">
      {/* Panel Header */}
      <div className="flex items-start justify-between gap-3 p-5 border-b border-[#EAE3D5] dark:border-[#2B2723]">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-lg font-bold text-[#1E1B18] dark:text-[#F5F1E8]">
              {detail?.ticker || stockRow?.ticker}
            </span>
            <span className="text-xs px-2 py-0.5 rounded-full bg-[#EFE9DC] dark:bg-[#26221E] text-[#5C5449] dark:text-[#BDB4A6]">
              {detail?.sector_label || stockRow?.sector_label}
            </span>
          </div>
          {detail?.as_of_date && (
            <p className="text-xs text-[#6E6659] dark:text-[#9E9588] mt-1">
              Market close · {formatDate(detail.as_of_date)}
            </p>
          )}
        </div>
        <button
          type="button"
          aria-label="Close detail panel"
          onClick={onClose}
          className="p-1.5 rounded-lg text-[#6E6659] dark:text-[#9E9588] hover:text-[#1E1B18] dark:hover:text-[#F5F1E8] hover:bg-[#EFE9DC] dark:hover:bg-[#26221E] transition-colors cursor-pointer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      {loading ? (
        <div className="p-5 flex flex-col gap-3 animate-pulse">
          <div className="grid grid-cols-2 gap-2.5">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-16 rounded-lg bg-[#EFE9DC] dark:bg-[#24201C]" />
            ))}
          </div>
          <div className="h-32 rounded-lg bg-[#EFE9DC] dark:bg-[#24201C]" />
          <div className="h-44 rounded-lg bg-[#EFE9DC] dark:bg-[#24201C]" />
        </div>
      ) : (
        <div className="p-5 flex flex-col gap-5 max-h-[650px] overflow-y-auto">
          {/* Quick AI Action */}
          <button
            type="button"
            onClick={() => onAskAi(detail?.ticker || stockRow?.ticker)}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-[#2563eb] hover:bg-[#1d4ed8] text-white px-4 py-2.5 text-xs font-semibold shadow-xs transition-colors cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5" />
            Ask AI Analyst about {detail?.ticker || stockRow?.ticker}
          </button>

          {/* Anomaly Alert Box if triggered */}
          {stockRow?.is_anomaly && (
            <div className="rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/50 p-3 flex items-start gap-2.5">
              <AlertTriangle className="w-4 h-4 text-amber-700 dark:text-amber-400 flex-shrink-0 mt-0.5" />
              <div className="text-xs text-amber-900 dark:text-amber-200">
                <div className="font-semibold">
                  Anomaly triggered ({formatDate(stockRow.anomaly_date)})
                </div>
                <div className="font-mono text-[11px] mt-1 opacity-90">
                  {(stockRow.triggered_rules || []).join(' · ')}
                </div>
              </div>
            </div>
          )}

          {/* Metric Grid */}
          {summary && (
            <div className="grid grid-cols-2 gap-2.5">
              <div className="rounded-lg bg-[#F4EFE4] dark:bg-[#201D1A] border border-[#E5DDD0] dark:border-[#2E2A25] p-3">
                <div className="text-[11px] text-[#6E6659] dark:text-[#9E9588]">Close / Vol</div>
                <div className="font-mono text-sm font-bold text-[#1E1B18] dark:text-[#F5F1E8] mt-1">
                  {formatUsd(summary.latest_close_usd)}
                </div>
                <div className="font-mono text-[11px] text-[#6E6659] dark:text-[#9E9588]">
                  Vol {formatVolume(summary.volume)}
                </div>
              </div>
              <div className="rounded-lg bg-[#F4EFE4] dark:bg-[#201D1A] border border-[#E5DDD0] dark:border-[#2E2A25] p-3">
                <div className="text-[11px] text-[#6E6659] dark:text-[#9E9588]">1D / 5D Return</div>
                <div
                  className={`font-mono text-sm font-bold mt-1 ${
                    summary.daily_return_pct >= 0
                      ? 'text-emerald-700 dark:text-emerald-400'
                      : 'text-rose-700 dark:text-rose-400'
                  }`}
                >
                  {formatPct(summary.daily_return_pct)}
                </div>
                <div className="font-mono text-[11px] text-[#6E6659] dark:text-[#9E9588]">
                  5D: {formatPct(summary.return_5d_pct)}
                </div>
              </div>
              <div className="rounded-lg bg-[#F4EFE4] dark:bg-[#201D1A] border border-[#E5DDD0] dark:border-[#2E2A25] p-3">
                <div className="text-[11px] text-[#6E6659] dark:text-[#9E9588]">
                  20D Z-Score / Vol
                </div>
                <div className="font-mono text-sm font-bold text-[#1E1B18] dark:text-[#F5F1E8] mt-1">
                  {summary.return_zscore_20d > 0 ? '+' : ''}
                  {summary.return_zscore_20d.toFixed(2)}σ
                </div>
                <div className="font-mono text-[11px] text-[#6E6659] dark:text-[#9E9588]">
                  Ratio: {summary.volume_ratio_20d.toFixed(2)}×
                </div>
              </div>
              <div className="rounded-lg bg-[#F4EFE4] dark:bg-[#201D1A] border border-[#E5DDD0] dark:border-[#2E2A25] p-3">
                <div className="text-[11px] text-[#6E6659] dark:text-[#9E9588]">Alpha vs SPY</div>
                <div
                  className={`font-mono text-sm font-bold mt-1 ${
                    summary.excess_return_vs_spy_pct >= 0
                      ? 'text-emerald-700 dark:text-emerald-400'
                      : 'text-rose-700 dark:text-rose-400'
                  }`}
                >
                  {formatPct(summary.excess_return_vs_spy_pct)}
                </div>
                <div className="font-mono text-[11px] text-[#6E6659] dark:text-[#9E9588]">
                  Daily excess
                </div>
              </div>
            </div>
          )}

          {/* Sector Peers */}
          {detail?.peers?.length > 0 && (
            <div>
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#6E6659] dark:text-[#9E9588] mb-2">
                <Users className="w-3.5 h-3.5" />
                Sector Peers (5D Rank)
              </div>
              <div className="rounded-lg border border-[#E6DFD1] dark:border-[#2B2723] divide-y divide-[#EFE9DC] dark:divide-[#26221E] overflow-hidden">
                {detail.peers.slice(0, 6).map((p) => {
                  const isCurrent = p.ticker === detail.ticker;
                  return (
                    <button
                      key={p.ticker}
                      type="button"
                      onClick={() => onSelectPeer(p.ticker)}
                      className={`w-full px-3 py-2 text-xs flex items-center justify-between transition-colors cursor-pointer ${
                        isCurrent
                          ? 'bg-blue-50/80 dark:bg-blue-950/40 font-semibold'
                          : 'bg-[#FCFBF7] dark:bg-[#171513] hover:bg-[#F4EFE4] dark:hover:bg-[#221F1B]'
                      }`}
                    >
                      <span className="font-mono text-[#1E1B18] dark:text-[#F5F1E8]">
                        {p.ticker}
                      </span>
                      <div className="flex items-center gap-3 font-mono">
                        <span className="text-[#6E6659] dark:text-[#9E9588]">
                          {formatUsd(p.close_usd)}
                        </span>
                        <span
                          className={
                            p.return_5d_pct >= 0
                              ? 'text-emerald-700 dark:text-emerald-400'
                              : 'text-rose-700 dark:text-rose-400'
                          }
                        >
                          {formatPct(p.return_5d_pct)}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Deduplicated Canonical News */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#6E6659] dark:text-[#9E9588]">
                <Newspaper className="w-3.5 h-3.5" />
                Canonical News (30D)
              </div>
              <span className="text-[11px] font-mono text-[#8C8375]">
                {detail?.news?.length || 0} stories
              </span>
            </div>

            {!detail?.news?.length ? (
              <div className="rounded-lg bg-[#F4EFE4] dark:bg-[#201D1A] p-3.5 text-xs text-[#6E6659] dark:text-[#9E9588]">
                No canonical news archived for {detail?.ticker} in the last 30 days.
              </div>
            ) : (
              <div className="flex flex-col gap-2.5">
                {detail.news.slice(0, 8).map((item) => (
                  <a
                    key={item.news_id}
                    href={item.url}
                    target="_blank"
                    rel="noreferrer"
                    className="group rounded-lg bg-[#F4EFE4]/70 dark:bg-[#201D1A] hover:bg-[#EFE8D9] dark:hover:bg-[#292520] border border-[#E6DFD1] dark:border-[#2E2A25] p-3 transition-colors block"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h4 className="text-xs font-semibold text-[#1E1B18] dark:text-[#F5F1E8] group-hover:text-blue-700 dark:group-hover:text-blue-400 leading-snug">
                        {item.title}
                      </h4>
                      <ExternalLink className="w-3.5 h-3.5 text-[#8C8375] flex-shrink-0 mt-0.5" />
                    </div>
                    <div className="flex flex-wrap items-center gap-2 mt-2 text-[11px] text-[#6E6659] dark:text-[#9E9588]">
                      <span>{item.publisher}</span>
                      <span>·</span>
                      <span className="font-mono">{formatDate(item.published_date)}</span>
                      {item.related_article_count > 1 && (
                        <span className="rounded-full bg-[#E8E0D0] dark:bg-[#2F2A24] px-2 py-0.5 text-[10px] font-mono font-medium text-[#4C453B] dark:text-[#D5CCC0]">
                          ×{item.related_article_count} sources
                        </span>
                      )}
                    </div>
                  </a>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
