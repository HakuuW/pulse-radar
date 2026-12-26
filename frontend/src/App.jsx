import React, { useCallback, useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import {
  AlertCircle,
  Calendar,
  Moon,
  Radio,
  RefreshCw,
  Sparkles,
  Sun,
} from 'lucide-react';
import KpiCards from './components/KpiCards';
import StockPriceChart from './components/StockPriceChart';
import SectorPerformanceChart from './components/SectorPerformanceChart';
import StockTable from './components/StockTable';
import StockDetailPanel from './components/StockDetailPanel';
import ChatPanel from './components/ChatPanel';
import { formatDate } from './utils/format';

export default function App() {
  // Default to warm beige light mode per user preference; toggleable to dark mode
  const [isDark, setIsDark] = useState(false);

  const [overview, setOverview] = useState(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [overviewError, setOverviewError] = useState(null);

  const [selectedTicker, setSelectedTicker] = useState('NVDA');
  const [windowDays, setWindowDays] = useState(30);
  const [stockDetail, setStockDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(true);
  const [detailsOpen, setDetailsOpen] = useState(false);

  const [sectorFilter, setSectorFilter] = useState('');
  const [anomaliesOnly, setAnomaliesOnly] = useState(false);

  const [chatOpen, setChatOpen] = useState(false);
  const [chatContextTicker, setChatContextTicker] = useState(null);
  const [pendingChatPrompt, setPendingChatPrompt] = useState(null);

  useEffect(() => {
    const root = document.documentElement;
    if (isDark) {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
  }, [isDark]);

  const fetchOverview = useCallback(async (forceRefresh = false) => {
    setOverviewLoading(true);
    setOverviewError(null);
    try {
      const { data } = await axios.get('/api/overview', {
        params: { anomaly_days: 5, refresh: forceRefresh },
      });
      setOverview(data);
    } catch (err) {
      setOverviewError(
        err.response?.data?.detail || err.message || 'Failed to load BigQuery overview.'
      );
    } finally {
      setOverviewLoading(false);
    }
  }, []);

  const fetchStockDetail = useCallback(async (ticker, days, forceRefresh = false) => {
    if (!ticker) return;
    setDetailLoading(true);
    try {
      const { data } = await axios.get(`/api/stocks/${encodeURIComponent(ticker)}`, {
        params: { days, refresh: forceRefresh },
      });
      setStockDetail(data);
    } catch (err) {
      console.error('Stock detail fetch failed:', err);
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchOverview(false);
  }, [fetchOverview]);

  useEffect(() => {
    fetchStockDetail(selectedTicker, windowDays, false);
  }, [selectedTicker, windowDays, fetchStockDetail]);

  const handleRefreshAll = async () => {
    await Promise.all([
      fetchOverview(true),
      fetchStockDetail(selectedTicker, windowDays, true),
    ]);
  };

  const handleSelectStockFromTable = (ticker) => {
    setSelectedTicker(ticker);
    setDetailsOpen(true);
  };

  const handleToggleSectorFromChart = (sectorKey) => {
    setSectorFilter((prev) => (prev === sectorKey ? '' : sectorKey));
  };

  const handleAskAiAboutTicker = (ticker) => {
    setChatContextTicker(ticker);
    setPendingChatPrompt(
      `How did ${ticker} perform over the last 7 days, and what are the key news catalysts or risks?`
    );
    setChatOpen(true);
  };

  const selectedStockRow = useMemo(
    () => overview?.stocks?.find((s) => s.ticker === selectedTicker) || null,
    [overview, selectedTicker]
  );

  return (
    <div className="min-h-screen bg-[#F5F1E8] dark:bg-[#0F0E0D] text-[#1E1B18] dark:text-[#F5F1E8] transition-colors">
      <div className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 py-6 flex flex-col gap-6">
        {/* Header */}
        <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-[#E3DCCE] dark:border-[#26221E]">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#FCFBF7] dark:bg-[#191714] border border-[#DFD7C8] dark:border-[#2E2A25] shadow-xs flex items-center justify-center text-blue-600 dark:text-blue-400">
              <Radio className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#1E1B18] dark:text-[#F5F1E8]">
                  Pulse Radar
                </h1>
                {overview?.as_of_date && (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-[#EFE9DC] dark:bg-[#221F1B] border border-[#E0D8C8] dark:border-[#322D28] px-2.5 py-0.5 text-xs font-mono text-[#5C5449] dark:text-[#BDB4A6]">
                    <Calendar className="w-3 h-3" />
                    {formatDate(overview.as_of_date)}
                  </span>
                )}
              </div>
              <p className="text-xs sm:text-sm text-[#6E6659] dark:text-[#9E9588] mt-0.5">
                US Tech, AI & Gaming Market Signals · BigQuery + dbt + Vertex AI
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              disabled={overviewLoading || detailLoading}
              onClick={handleRefreshAll}
              className="inline-flex items-center gap-2 rounded-lg bg-[#FCFBF7] dark:bg-[#191714] hover:bg-[#EFE9DC] dark:hover:bg-[#25211D] border border-[#DFD7C8] dark:border-[#2E2A25] px-3.5 py-2 text-xs font-semibold text-[#342F28] dark:text-[#E7E1D7] shadow-xs transition-colors disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${overviewLoading || detailLoading ? 'animate-spin' : ''}`}
              />
              <span>Refresh</span>
            </button>

            <button
              type="button"
              onClick={() => setChatOpen(true)}
              className="inline-flex items-center gap-2 rounded-lg bg-[#2563eb] hover:bg-[#1d4ed8] text-white px-4 py-2 text-xs font-semibold shadow-xs transition-colors cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>AI Analyst</span>
            </button>

            <button
              type="button"
              aria-label={isDark ? 'Switch to warm beige light mode' : 'Switch to dark mode'}
              title={isDark ? 'Switch to light beige mode' : 'Switch to dark mode'}
              onClick={() => setIsDark((d) => !d)}
              className="p-2 rounded-lg bg-[#FCFBF7] dark:bg-[#191714] hover:bg-[#EFE9DC] dark:hover:bg-[#25211D] border border-[#DFD7C8] dark:border-[#2E2A25] text-[#4C453B] dark:text-[#D5CCC0] shadow-xs transition-colors cursor-pointer"
            >
              {isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </header>

        {/* Error Alert Banner */}
        {overviewError && (
          <div className="rounded-xl bg-rose-50 dark:bg-rose-950/30 border border-rose-200 dark:border-rose-800/50 p-4 flex items-center justify-between gap-4 text-rose-800 dark:text-rose-200">
            <div className="flex items-center gap-2.5 text-sm">
              <AlertCircle className="w-4 h-4 flex-shrink-0" />
              <span>{overviewError}</span>
            </div>
            <button
              type="button"
              onClick={() => fetchOverview(true)}
              className="text-xs font-semibold underline cursor-pointer"
            >
              Retry
            </button>
          </div>
        )}

        {/* 1. KPI Summary Cards */}
        <KpiCards
          kpis={overview?.kpis}
          loading={overviewLoading}
          onFilterAnomalies={() => setAnomaliesOnly((v) => !v)}
          onSelectLeadingSector={(sec) =>
            setSectorFilter((prev) => (prev === sec ? '' : sec))
          }
        />

        {/* 2. Analytical Charts (Strict 1 Chart Per Row for Clarity) */}
        <section className="grid grid-cols-1 gap-5">
          <StockPriceChart
            stocks={overview?.stocks || []}
            selectedTicker={selectedTicker}
            onSelectTicker={(ticker) => setSelectedTicker(ticker)}
            detail={stockDetail}
            loading={detailLoading}
            windowDays={windowDays}
            onChangeWindow={setWindowDays}
            isDark={isDark}
          />

          <SectorPerformanceChart
            sectorSummary={overview?.sector_summary || []}
            activeSector={sectorFilter}
            onToggleSector={handleToggleSectorFromChart}
            loading={overviewLoading}
            isDark={isDark}
          />
        </section>

        {/* 3. Main Content Split: Equity Screener Table + Slide-in Details Panel */}
        <section className="flex flex-col lg:flex-row gap-5 items-start">
          <div
            className={`w-full transition-all duration-300 ${
              detailsOpen ? 'lg:w-2/3' : 'lg:w-full'
            }`}
          >
            <StockTable
              stocks={overview?.stocks || []}
              sectors={overview?.sectors || []}
              selectedTicker={selectedTicker}
              detailsOpen={detailsOpen}
              onSelectStock={handleSelectStockFromTable}
              sectorFilter={sectorFilter}
              onChangeSectorFilter={setSectorFilter}
              anomaliesOnly={anomaliesOnly}
              onToggleAnomaliesOnly={() => setAnomaliesOnly((v) => !v)}
              loading={overviewLoading}
            />
          </div>

          {detailsOpen && (
            <div className="w-full lg:w-1/3 transition-all duration-300">
              <StockDetailPanel
                detail={stockDetail}
                stockRow={selectedStockRow}
                loading={detailLoading}
                onClose={() => setDetailsOpen(false)}
                onSelectPeer={(peerTicker) => setSelectedTicker(peerTicker)}
                onAskAi={handleAskAiAboutTicker}
              />
            </div>
          )}
        </section>
      </div>

      {/* Slide-Over AI Research Analyst Drawer */}
      <ChatPanel
        isOpen={chatOpen}
        onClose={() => setChatOpen(false)}
        contextTicker={chatContextTicker}
        onClearContextTicker={() => setChatContextTicker(null)}
        pendingPrompt={pendingChatPrompt}
        onConsumePendingPrompt={() => setPendingChatPrompt(null)}
      />
    </div>
  );
}
