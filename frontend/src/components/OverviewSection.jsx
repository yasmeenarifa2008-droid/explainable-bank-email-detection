import { ShieldCheck, ShieldAlert, Activity, Gauge, ArrowRight, AlertTriangle } from 'lucide-react';
import StatCard from './StatCard';
import HistoryTable from './HistoryTable';

export default function OverviewSection({
  history,
  loadingHistory,
  onSelectItem,
  onNavigateAnalyze,
  onNavigateHistory,
}) {
  const total = history.length;
  const fakeCount = history.filter((item) => item.prediction === 'FAKE').length;
  const uncertainCount = history.filter((item) => item.prediction === 'UNCERTAIN').length;
  const genuineCount = total - fakeCount - uncertainCount;
  const avgRisk =
    total > 0
      ? Math.round(history.reduce((sum, item) => sum + (Number(item.risk_score) || 0), 0) / total)
      : 0;

  const fakePct = total > 0 ? Math.round((fakeCount / total) * 100) : 0;
  const uncertainPct = total > 0 ? Math.round((uncertainCount / total) * 100) : 0;
  const genuinePct = total > 0 ? Math.max(0, 100 - fakePct - uncertainPct) : 0;

  // Risk bucket distribution
  const buckets = [
    { label: 'Low (0–24)', count: history.filter((i) => i.risk_score < 25).length, color: 'bg-emerald-500' },
    { label: 'Moderate (25–49)', count: history.filter((i) => i.risk_score >= 25 && i.risk_score < 50).length, color: 'bg-amber-500' },
    { label: 'High (50–74)', count: history.filter((i) => i.risk_score >= 50 && i.risk_score < 75).length, color: 'bg-orange-500' },
    { label: 'Critical (75–100)', count: history.filter((i) => i.risk_score >= 75).length, color: 'bg-rose-600' },
  ];

  // Top recurring indicators
  const indicatorCounts = new Map();
  for (const item of history) {
    for (const ind of item.indicators || []) {
      if (/no major|not provided/i.test(ind)) continue;
      indicatorCounts.set(ind, (indicatorCounts.get(ind) || 0) + 1);
    }
  }
  const topIndicators = [...indicatorCounts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4);

  return (
    <div className="space-y-6 animate-fade-in-up">
      {/* Hero Banner */}
      <div className="overflow-hidden rounded-2xl bg-gradient-to-br from-[#0B1221] via-[#101D38] to-[#1D4ED8] p-6 text-white shadow-sm sm:p-7">
        <div className="flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
          <div className="max-w-xl">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-[11px] font-medium text-blue-100">
              Explainable Banking Phishing Defense
            </span>
            <h2 className="mt-3 text-xl font-bold tracking-tight sm:text-2xl">
              Detect fake bank alerts and explain every risk signal.
            </h2>
            <p className="mt-2 text-xs leading-relaxed text-blue-100/90 sm:text-sm">
              Beyond binary Fake vs. Genuine labels, inspect ranked explanations, suspicious
              phrases, risky URLs, and sender spoofing warnings for every transaction email.
            </p>
          </div>
          <button
            type="button"
            onClick={onNavigateAnalyze}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-[#0B1221] shadow-lg transition hover:bg-blue-50"
          >
            <span>Start Email Scan</span>
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Emails Analyzed"
          value={total}
          helper="Recent scan records loaded"
          icon={Activity}
          accent="blue"
        />
        <StatCard
          label="Fake Detected"
          value={fakeCount}
          helper={`${fakePct}% flagged as suspicious`}
          icon={ShieldAlert}
          accent="rose"
        />
        <StatCard
          label="Genuine Alerts"
          value={genuineCount}
          helper={`${genuinePct}% cleared as low risk`}
          icon={ShieldCheck}
          accent="emerald"
        />
        <StatCard
          label="Average Risk Score"
          value={`${avgRisk}/100`}
          helper="Mean risk across recent scans"
          icon={Gauge}
          accent="amber"
        />
      </div>

      {/* Charts / Breakdown Row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Risk Distribution */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h3 className="text-sm font-semibold text-slate-900">Risk Score Distribution</h3>
          <p className="text-xs text-slate-500">Breakdown of scanned emails by severity band.</p>

          {/* Classification ratio bar */}
          <div className="mt-4">
            <div className="mb-1.5 flex items-center justify-between text-xs font-medium">
              <span className="text-rose-700">FAKE ({fakePct}%)</span>
              {uncertainCount > 0 && (
                <span className="text-amber-700">UNCERTAIN ({uncertainPct}%)</span>
              )}
              <span className="text-emerald-700">GENUINE ({genuinePct}%)</span>
            </div>
            <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-100">
              {fakePct > 0 && (
                <div
                  className="bg-rose-500 transition-all duration-500"
                  style={{ width: `${fakePct}%` }}
                />
              )}
              {uncertainPct > 0 && (
                <div
                  className="bg-amber-400 transition-all duration-500"
                  style={{ width: `${uncertainPct}%` }}
                />
              )}
              {genuinePct > 0 && (
                <div
                  className="bg-emerald-500 transition-all duration-500"
                  style={{ width: `${genuinePct}%` }}
                />
              )}
            </div>
          </div>

          <div className="mt-5 space-y-3">
            {buckets.map((bucket) => {
              const pct = total > 0 ? Math.round((bucket.count / total) * 100) : 0;
              return (
                <div key={bucket.label}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-700">{bucket.label}</span>
                    <span className="text-slate-500 tabular-nums">
                      {bucket.count} ({pct}%)
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${bucket.color}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Top Suspicious Indicators */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h3 className="text-sm font-semibold text-slate-900">Top Triggered Indicators</h3>
          <p className="text-xs text-slate-500">
            Most frequent warning signals across recent analyses.
          </p>

          {topIndicators.length === 0 ? (
            <div className="mt-6 flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 bg-slate-50 py-10 text-center">
              <ShieldCheck className="h-7 w-7 text-emerald-500" />
              <p className="mt-2 text-xs font-medium text-slate-600">
                No recurring threat indicators yet.
              </p>
            </div>
          ) : (
            <div className="mt-4 space-y-3">
              {topIndicators.map(([label, count]) => {
                const maxCount = topIndicators[0][1] || 1;
                const widthPct = Math.round((count / maxCount) * 100);
                return (
                  <div
                    key={label}
                    className="rounded-lg border border-slate-100 bg-slate-50/70 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-2 text-xs font-medium text-slate-800">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-rose-500" />
                        {label}
                      </span>
                      <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-700 shadow-2xs tabular-nums">
                        {count}x
                      </span>
                    </div>
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200/70">
                      <div
                        className="h-full rounded-full bg-blue-600 transition-all duration-500"
                        style={{ width: `${widthPct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Recent Activity */}
      <div className="rounded-xl border border-slate-200/80 bg-white shadow-xs">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Recent Analysis History</h3>
            <p className="text-xs text-slate-500">Click any row to inspect its explanation.</p>
          </div>
          <button
            type="button"
            onClick={onNavigateHistory}
            className="text-xs font-semibold text-blue-600 hover:text-blue-700"
          >
            View All →
          </button>
        </div>
        <HistoryTable
          items={history.slice(0, 5)}
          loading={loadingHistory}
          onSelect={onSelectItem}
          showControls={false}
        />
      </div>
    </div>
  );
}
