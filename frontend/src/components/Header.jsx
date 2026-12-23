import { Menu, RefreshCw, ShieldAlert } from 'lucide-react';
import { getSourceMeta } from '../utils/formatters';

const TAB_TITLES = {
  overview: {
    title: 'Security Overview',
    subtitle: 'Monitor fake bank email threats, risk distribution, and recent scans.',
  },
  analyze: {
    title: 'Email Threat Analyzer',
    subtitle: 'Inspect suspicious transaction alerts with transparent, explainable risk signals.',
  },
  history: {
    title: 'Analysis History',
    subtitle: 'Review and inspect previously scanned transaction emails and their explanations.',
  },
};

export default function Header({
  activeTab,
  apiStatus,
  activeSource,
  onOpenMobile,
  onRefresh,
  refreshing,
  onQuickAnalyze,
}) {
  const meta = TAB_TITLES[activeTab] || TAB_TITLES.overview;
  const sourceKey =
    apiStatus === 'offline' ? 'mock_data' : activeSource || 'rule_based_demo';
  const sourceMeta = getSourceMeta(sourceKey);

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur-sm">
      <div className="flex items-center justify-between gap-4 px-4 py-3.5 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onOpenMobile}
            aria-label="Open navigation menu"
            className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>
          <div className="min-w-0">
            <h1 className="truncate text-lg font-semibold tracking-tight text-slate-900">
              {meta.title}
            </h1>
            <p className="hidden truncate text-xs text-slate-500 sm:block">{meta.subtitle}</p>
          </div>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <span
            title={sourceMeta.desc}
            className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium sm:inline-flex ${sourceMeta.badgeClass}`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${sourceMeta.dotClass}`} />
            {sourceMeta.label}
          </span>

          <button
            type="button"
            onClick={onRefresh}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            <span className="hidden sm:inline">Refresh</span>
          </button>

          {activeTab !== 'analyze' && (
            <button
              type="button"
              onClick={onQuickAnalyze}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white shadow-xs transition hover:bg-blue-700"
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              <span>Analyze Email</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
