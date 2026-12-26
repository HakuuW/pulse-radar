import { format, parseISO } from 'date-fns';

export function formatDate(isoStr) {
  if (!isoStr) return '—';
  try {
    return format(parseISO(isoStr), 'MMM dd, yyyy');
  } catch {
    return isoStr;
  }
}

export function formatShortDate(isoStr) {
  if (!isoStr) return '—';
  try {
    return format(parseISO(isoStr), 'MMM dd');
  } catch {
    return isoStr;
  }
}

export function formatPct(val) {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  const sign = val > 0 ? '+' : '';
  return `${sign}${Number(val).toFixed(2)}%`;
}

export function formatUsd(val) {
  if (val === null || val === undefined || Number.isNaN(val)) return '—';
  return `$${Number(val).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatVolume(val) {
  if (!val) return '0';
  if (val >= 1_000_000_000) return `${(val / 1_000_000_000).toFixed(2)}B`;
  if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(1)}M`;
  if (val >= 1_000) return `${(val / 1_000).toFixed(1)}K`;
  return String(val);
}
