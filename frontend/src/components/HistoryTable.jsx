import { useMemo, useState } from 'react';
import { Search, ShieldAlert, ShieldCheck, ShieldQuestion, ChevronRight, Inbox } from 'lucide-react';
import { formatTimestamp, getRiskMeta, getSourceMeta } from '../utils/formatters';

export default function HistoryTable({ items = [], loading = false, onSelect, showControls = true }) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('ALL');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((item) => {
      if (filter !== 'ALL' && item.prediction !== filter) return false;
      if (!q) return true;
      return (
        String(item.subject || '').toLowerCase().includes(q) ||
        String(item.sender || '').toLowerCase().includes(q) ||
        String(item.body_preview || '').toLowerCase().includes(q)
      );
    });
  }, [items, query, filter]);

  if (loading) {
    return (
      <div className="space-y-3 p-5">
        <div className="skeleton-shimmer h-12 w-full rounded-lg" />
        <div className="skeleton-shimmer h-12 w-full rounded-lg" />
        <div className="skeleton-shimmer h-12 w-full rounded-lg" />
      </div>
    );
  }

  return (
    <div>
      {showControls && (
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search subject, sender, or preview..."
              className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
            />
          </div>

          <div className="flex items-center gap-1.5">
            {['ALL', 'FAKE', 'UNCERTAIN', 'GENUINE'].map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setFilter(option)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  filter === option
                    ? 'bg-[#0B1221] text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {option === 'ALL' ? 'All' : option}
              </button>
            ))}
          </div>
        </div>
      )}

      {filtered.length === 0 ? (
        <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-slate-100 text-slate-400">
            <Inbox className="h-5 w-5" />
          </div>
          <p className="mt-3 text-sm font-medium text-slate-700">No analysis records found</p>
          <p className="mt-1 text-xs text-slate-500">
            {items.length === 0
              ? 'Analyze an email to start building your detection history.'
              : 'Try adjusting your search query or filter.'}
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-left">
            <thead>
              <tr className="border-b border-slate-100 bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                <th className="px-5 py-3">Email</th>
                <th className="px-4 py-3">Verdict</th>
                <th className="px-4 py-3">Risk Score</th>
                <th className="px-4 py-3">Source</th>
                <th className="px-4 py-3">Analyzed</th>
                <th className="px-4 py-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((item) => {
                const isFake = item.prediction === 'FAKE';
                const isUncertain = item.prediction === 'UNCERTAIN';
                const riskMeta = getRiskMeta(item.risk_score);
                const sourceMeta = getSourceMeta(item.prediction_source);

                return (
                  <tr
                    key={`${item.id}-${item.created_at || item.analyzed_at}`}
                    onClick={() => onSelect && onSelect(item)}
                    className="cursor-pointer transition hover:bg-blue-50/40"
                  >
                    <td className="max-w-xs px-5 py-3.5">
                      <p className="truncate text-sm font-medium text-slate-900">{item.subject}</p>
                      <p className="truncate text-xs text-slate-500">
                        {item.sender || 'No sender provided'}
                      </p>
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                          isFake
                            ? 'border-rose-200 bg-rose-50 text-rose-700'
                            : isUncertain
                            ? 'border-amber-200 bg-amber-50 text-amber-800'
                            : 'border-emerald-200 bg-emerald-50 text-emerald-700'
                        }`}
                      >
                        {isFake ? (
                          <ShieldAlert className="h-3 w-3" />
                        ) : isUncertain ? (
                          <ShieldQuestion className="h-3 w-3" />
                        ) : (
                          <ShieldCheck className="h-3 w-3" />
                        )}
                        {item.prediction}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-2.5">
                        <div className="h-2 w-16 overflow-hidden rounded-full bg-slate-100">
                          <div
                            className={`h-full rounded-full ${riskMeta.barClass}`}
                            style={{ width: `${Math.min(100, Math.max(0, item.risk_score))}%` }}
                          />
                        </div>
                        <span className="text-xs font-semibold text-slate-800 tabular-nums">
                          {item.risk_score}
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${sourceMeta.badgeClass}`}
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${sourceMeta.dotClass}`} />
                        {sourceMeta.label}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-500 tabular-nums">
                      {formatTimestamp(item.created_at || item.analyzed_at)}
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <ChevronRight className="inline-block h-4 w-4 text-slate-400" />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
