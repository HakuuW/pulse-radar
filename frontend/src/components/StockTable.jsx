import React, { useMemo, useState, useRef, useEffect } from 'react';
import {
  AlertTriangle,
  ArrowUpDown,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Filter,
  Search,
} from 'lucide-react';
import { formatDate, formatPct, formatUsd } from '../utils/format';

const PAGE_SIZE = 15;

export default function StockTable({
  stocks,
  sectors,
  selectedTicker,
  detailsOpen,
  onSelectStock,
  sectorFilter,
  onChangeSectorFilter,
  anomaliesOnly,
  onToggleAnomaliesOnly,
  loading,
}) {
  const [search, setSearch] = useState('');
  const [sortBy, setSortBy] = useState('default'); // 'default' | 'daily_return_pct' | 'return_5d_pct' | 'excess_return_vs_spy_pct' | 'return_zscore_20d' | 'volume_ratio_20d'
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);
  const [sectorMenuOpen, setSectorMenuOpen] = useState(false);
  const sectorMenuRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (sectorMenuRef.current && !sectorMenuRef.current.contains(e.target)) {
        setSectorMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    setPage(1);
  }, [search, sectorFilter, anomaliesOnly, sortBy, sortDir]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = (stocks || []).filter((s) => {
      if (sectorFilter && s.sector !== sectorFilter) return false;
      if (anomaliesOnly && !s.is_anomaly) return false;
      if (q) {
        const hitTicker = s.ticker.toLowerCase().includes(q);
        const hitSector = s.sector_label.toLowerCase().includes(q);
        if (!hitTicker && !hitSector) return false;
      }
      return true;
    });

    if (sortBy !== 'default') {
      list = [...list].sort((a, b) => {
        const av = a[sortBy] ?? 0;
        const bv = b[sortBy] ?? 0;
        return sortDir === 'asc' ? av - bv : bv - av;
      });
    }
    return list;
  }, [stocks, search, sectorFilter, anomaliesOnly, sortBy, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const pageRows = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const toggleSort = (col) => {
    if (sortBy === col) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'));
    } else {
      setSortBy(col);
      setSortDir('desc');
    }
  };

  const activeSectorLabel =
    sectors?.find((s) => s.key === sectorFilter)?.label || 'All Sectors';

  return (
    <div className="flex flex-col gap-3">
      {/* Toolbar (z-30 so dropdown menu layers cleanly above sticky table header z-10) */}
      <div className="relative z-30 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 flex-1 min-w-[220px]">
          <div className="relative flex-1 max-w-xs">
            <Search className="w-4 h-4 text-[#7D7466] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search ticker or sector..."
              className="w-full bg-[#FCFBF7] dark:bg-[#171513] border border-[#DFD7C8] dark:border-[#2E2A25] rounded-lg pl-9 pr-3 py-2 text-sm text-[#1E1B18] dark:text-[#F5F1E8] placeholder-[#8C8375] shadow-xs focus:outline-none focus:ring-2 focus:ring-blue-500/40 focus:border-blue-500 transition-all"
            />
          </div>

          {/* Sector Filter Dropdown */}
          <div className="relative z-30" ref={sectorMenuRef}>
            <button
              type="button"
              onClick={() => setSectorMenuOpen((o) => !o)}
              className="inline-flex items-center gap-2 rounded-lg bg-[#FCFBF7] dark:bg-[#171513] hover:bg-[#F3EDE0] dark:hover:bg-[#221F1B] border border-[#DFD7C8] dark:border-[#2E2A25] px-3.5 py-2 text-sm font-medium text-[#342F28] dark:text-[#E7E1D7] shadow-xs transition-colors cursor-pointer"
            >
              <Filter className="w-3.5 h-3.5 text-[#6E6659] dark:text-[#9E9588]" />
              <span>{activeSectorLabel}</span>
              <ChevronDown className="w-4 h-4 text-[#6E6659] dark:text-[#9E9588]" />
            </button>

            {sectorMenuOpen && (
              <div className="absolute left-0 mt-2 w-56 rounded-xl bg-[#FCFBF7] dark:bg-[#1B1815] border border-[#DDD4C4] dark:border-[#332E29] shadow-xl py-1 z-30">
                <button
                  type="button"
                  onClick={() => {
                    onChangeSectorFilter('');
                    setSectorMenuOpen(false);
                  }}
                  className={`w-full px-3.5 py-2 text-left text-xs font-medium hover:bg-[#F3EDE0] dark:hover:bg-[#25211D] transition-colors cursor-pointer ${
                    !sectorFilter
                      ? 'text-blue-600 dark:text-blue-400 bg-blue-50/70 dark:bg-blue-950/30'
                      : 'text-[#1E1B18] dark:text-[#E7E1D7]'
                  }`}
                >
                  All Sectors
                </button>
                {(sectors || []).map((sec) => (
                  <button
                    key={sec.key}
                    type="button"
                    onClick={() => {
                      onChangeSectorFilter(sec.key);
                      setSectorMenuOpen(false);
                    }}
                    className={`w-full px-3.5 py-2 text-left text-xs font-medium hover:bg-[#F3EDE0] dark:hover:bg-[#25211D] transition-colors cursor-pointer ${
                      sectorFilter === sec.key
                        ? 'text-blue-600 dark:text-blue-400 bg-blue-50/70 dark:bg-blue-950/30'
                        : 'text-[#1E1B18] dark:text-[#E7E1D7]'
                    }`}
                  >
                    {sec.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Anomalies Only Pill Toggle */}
          <button
            type="button"
            onClick={onToggleAnomaliesOnly}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-sm font-medium transition-all cursor-pointer shadow-xs ${
              anomaliesOnly
                ? 'bg-amber-100/90 dark:bg-amber-950/60 border-amber-400/80 dark:border-amber-700 text-amber-900 dark:text-amber-200'
                : 'bg-[#FCFBF7] dark:bg-[#171513] border-[#DFD7C8] dark:border-[#2E2A25] text-[#4C453B] dark:text-[#BDB4A6] hover:bg-[#F3EDE0] dark:hover:bg-[#221F1B]'
            }`}
          >
            <AlertTriangle className="w-3.5 h-3.5" />
            <span>Anomalies Only</span>
          </button>
        </div>

        <span className="text-xs font-mono text-[#6E6659] dark:text-[#9E9588]">
          {filtered.length} of {stocks?.length || 0} equities
        </span>
      </div>

      {/* Data Table Card */}
      <div className="rounded-xl bg-[#FCFBF7] dark:bg-[#171513] border border-[#E4DDD0] dark:border-[#2B2723] shadow-xs overflow-hidden">
        <div className="overflow-x-auto max-h-[600px]">
          <table className="w-full text-left border-collapse">
            <thead className="sticky top-0 z-10 bg-[#EFE9DC] dark:bg-[#1F1C18] border-b border-[#E0D8C8] dark:border-[#2E2A25] text-[11px] font-semibold uppercase tracking-wider text-[#5C5449] dark:text-[#A89F91]">
              <tr>
                <th className="py-3 px-4">Ticker</th>
                <th className="py-3 px-3">Price</th>
                <th className="py-3 px-3">
                  <button
                    type="button"
                    onClick={() => toggleSort('daily_return_pct')}
                    className="inline-flex items-center gap-1 hover:text-[#1E1B18] dark:hover:text-[#F5F1E8] cursor-pointer"
                  >
                    1D % <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-3">
                  <button
                    type="button"
                    onClick={() => toggleSort('return_5d_pct')}
                    className="inline-flex items-center gap-1 hover:text-[#1E1B18] dark:hover:text-[#F5F1E8] cursor-pointer"
                  >
                    5D % <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                {!detailsOpen && (
                  <th className="py-3 px-3 hidden md:table-cell">
                    <button
                      type="button"
                      onClick={() => toggleSort('excess_return_vs_spy_pct')}
                      className="inline-flex items-center gap-1 hover:text-[#1E1B18] dark:hover:text-[#F5F1E8] cursor-pointer"
                    >
                      vs SPY <ArrowUpDown className="w-3 h-3" />
                    </button>
                  </th>
                )}
                <th className="py-3 px-3">
                  <button
                    type="button"
                    onClick={() => toggleSort('return_zscore_20d')}
                    className="inline-flex items-center gap-1 hover:text-[#1E1B18] dark:hover:text-[#F5F1E8] cursor-pointer"
                  >
                    20D |Z| <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-3 hidden sm:table-cell">
                  <button
                    type="button"
                    onClick={() => toggleSort('volume_ratio_20d')}
                    className="inline-flex items-center gap-1 hover:text-[#1E1B18] dark:hover:text-[#F5F1E8] cursor-pointer"
                  >
                    Vol Ratio <ArrowUpDown className="w-3 h-3" />
                  </button>
                </th>
                <th className="py-3 px-4 text-right">Signal</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EDE7DA] dark:divide-[#26221E] text-sm">
              {loading ? (
                Array.from({ length: 8 }).map((_, idx) => (
                  <tr key={idx}>
                    <td colSpan={8} className="px-4 py-3.5">
                      <div className="h-4 bg-[#EFE9DC] dark:bg-[#25211D] rounded animate-pulse" />
                    </td>
                  </tr>
                ))
              ) : pageRows.length === 0 ? (
                <tr>
                  <td
                    colSpan={8}
                    className="py-12 text-center text-sm text-[#6E6659] dark:text-[#9E9588]"
                  >
                    No equities match the active filters.
                  </td>
                </tr>
              ) : (
                pageRows.map((row) => {
                  const isSelected = detailsOpen && row.ticker === selectedTicker;
                  const absZ = Math.abs(row.return_zscore_20d ?? 0);
                  const zPct = Math.min(100, Math.round((absZ / 3.0) * 100));
                  const zBarColor =
                    absZ >= 2.0
                      ? 'bg-rose-500'
                      : absZ >= 1.3
                        ? 'bg-amber-500'
                        : 'bg-emerald-500';

                  return (
                    <tr
                      key={row.ticker}
                      onClick={() => onSelectStock(row.ticker)}
                      className={`cursor-pointer transition-colors ${
                        isSelected
                          ? 'bg-blue-50/85 dark:bg-blue-950/40 hover:bg-blue-100/70 dark:hover:bg-blue-950/60'
                          : 'hover:bg-[#F4EFE4] dark:hover:bg-[#211E1A]'
                      }`}
                    >
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2.5">
                          <span className="font-mono font-semibold text-xs px-2 py-0.5 rounded bg-[#EFE9DC] dark:bg-[#282420] text-[#1E1B18] dark:text-[#F5F1E8]">
                            {row.ticker}
                          </span>
                          <span className="text-xs text-[#6E6659] dark:text-[#9E9588] truncate max-w-[130px] hidden xl:inline">
                            {row.sector_label}
                          </span>
                        </div>
                      </td>
                      <td className="py-3 px-3 font-mono text-xs text-[#1E1B18] dark:text-[#F5F1E8]">
                        {formatUsd(row.close_usd)}
                      </td>
                      <td
                        className={`py-3 px-3 font-mono text-xs font-semibold ${
                          row.daily_return_pct >= 0
                            ? 'text-emerald-700 dark:text-emerald-400'
                            : 'text-rose-700 dark:text-rose-400'
                        }`}
                      >
                        {formatPct(row.daily_return_pct)}
                      </td>
                      <td
                        className={`py-3 px-3 font-mono text-xs font-medium ${
                          row.return_5d_pct >= 0
                            ? 'text-emerald-700 dark:text-emerald-400'
                            : 'text-rose-700 dark:text-rose-400'
                        }`}
                      >
                        {formatPct(row.return_5d_pct)}
                      </td>
                      {!detailsOpen && (
                        <td
                          className={`py-3 px-3 font-mono text-xs hidden md:table-cell ${
                            row.excess_return_vs_spy_pct >= 0
                              ? 'text-emerald-700 dark:text-emerald-400'
                              : 'text-rose-700 dark:text-rose-400'
                          }`}
                        >
                          {formatPct(row.excess_return_vs_spy_pct)}
                        </td>
                      )}
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-2 min-w-[96px]">
                          <div className="w-14 h-1.5 rounded-full bg-[#E3DCCE] dark:bg-[#2F2B26] overflow-hidden">
                            <div
                              className={`h-full rounded-full transition-all ${zBarColor}`}
                              style={{ width: `${Math.max(8, zPct)}%` }}
                            />
                          </div>
                          <span className="font-mono text-xs text-[#4C453B] dark:text-[#CFC7B9]">
                            {row.return_zscore_20d > 0 ? '+' : ''}
                            {row.return_zscore_20d.toFixed(2)}
                          </span>
                        </div>
                      </td>
                      <td className="py-3 px-3 font-mono text-xs text-[#4C453B] dark:text-[#CFC7B9] hidden sm:table-cell">
                        <span
                          className={
                            row.volume_ratio_20d >= 2.0
                              ? 'font-semibold text-amber-700 dark:text-amber-400'
                              : ''
                          }
                        >
                          {row.volume_ratio_20d.toFixed(2)}×
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right">
                        {row.is_anomaly ? (
                          <span
                            title={`Triggered on ${formatDate(row.anomaly_date)}`}
                            className="inline-flex items-center gap-1 rounded-full bg-amber-100/90 dark:bg-amber-950/60 border border-amber-300/80 dark:border-amber-800/60 px-2 py-0.5 text-[11px] font-medium text-amber-900 dark:text-amber-300"
                          >
                            <AlertTriangle className="w-3 h-3" />
                            Alert
                          </span>
                        ) : (
                          <span className="text-xs text-[#8C8375] dark:text-[#6E6659]">Normal</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Icon-Only Pagination Footer */}
        <div className="flex items-center justify-between px-4 py-3 border-t border-[#E6DFD1] dark:border-[#2B2723] bg-[#F7F3EA] dark:bg-[#1B1815]">
          <span className="text-xs font-mono text-[#6E6659] dark:text-[#9E9588]">
            Page {safePage} / {totalPages}
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label="First page"
              disabled={safePage <= 1}
              onClick={() => setPage(1)}
              className="p-1.5 rounded-lg border border-[#DDD4C4] dark:border-[#322D28] bg-[#FCFBF7] dark:bg-[#171513] text-[#4C453B] dark:text-[#D5CCC0] hover:bg-[#EFE9DC] dark:hover:bg-[#25211D] transition-colors disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
            >
              <ChevronsLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              aria-label="Previous page"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="p-1.5 rounded-lg border border-[#DDD4C4] dark:border-[#322D28] bg-[#FCFBF7] dark:bg-[#171513] text-[#4C453B] dark:text-[#D5CCC0] hover:bg-[#EFE9DC] dark:hover:bg-[#25211D] transition-colors disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              aria-label="Next page"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="p-1.5 rounded-lg border border-[#DDD4C4] dark:border-[#322D28] bg-[#FCFBF7] dark:bg-[#171513] text-[#4C453B] dark:text-[#D5CCC0] hover:bg-[#EFE9DC] dark:hover:bg-[#25211D] transition-colors disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
            <button
              type="button"
              aria-label="Last page"
              disabled={safePage >= totalPages}
              onClick={() => setPage(totalPages)}
              className="p-1.5 rounded-lg border border-[#DDD4C4] dark:border-[#322D28] bg-[#FCFBF7] dark:bg-[#171513] text-[#4C453B] dark:text-[#D5CCC0] hover:bg-[#EFE9DC] dark:hover:bg-[#25211D] transition-colors disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
            >
              <ChevronsRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
