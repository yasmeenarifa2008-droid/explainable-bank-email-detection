import {
  LayoutDashboard,
  ShieldAlert,
  History,
  ShieldCheck,
  RefreshCw,
  X,
  Server,
  LogOut,
  UserCircle2,
} from 'lucide-react';
import { getApiBaseUrl } from '../services/api';

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'analyze', label: 'Analyze Email', icon: ShieldAlert },
  { id: 'history', label: 'Analysis History', icon: History },
];

export default function Sidebar({
  activeTab,
  onSelectTab,
  apiStatus,
  onCheckHealth,
  checkingHealth,
  mobileOpen,
  onCloseMobile,
  historyCount,
  user,
  onSignOut,
}) {
  const baseUrl = getApiBaseUrl();

  const statusConfig = {
    online: {
      dot: 'bg-emerald-400',
      label: 'Backend Connected',
      text: 'text-emerald-300',
      hint: baseUrl,
    },
    offline: {
      dot: 'bg-amber-400',
      label: 'Offline Mock Mode',
      text: 'text-amber-300',
      hint: 'Start FastAPI on :8000 for live API',
    },
    checking: {
      dot: 'bg-blue-400 animate-pulse',
      label: 'Checking API...',
      text: 'text-blue-200',
      hint: baseUrl,
    },
  }[apiStatus] || {
    dot: 'bg-slate-400',
    label: 'Unknown',
    text: 'text-slate-300',
    hint: baseUrl,
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#0B1221] text-slate-200">
      {/* Brand */}
      <div className="flex items-center justify-between border-b border-white/10 px-5 py-5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 shadow-lg shadow-blue-900/50">
            <ShieldCheck className="h-5 w-5 text-white" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight text-white">BankGuard AI</p>
            <p className="text-[11px] text-slate-400">Explainable Email Defense</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white lg:hidden"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-1 px-3 py-5" aria-label="Primary navigation">
        <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
          Security Workspace
        </p>
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const isActive = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => {
                onSelectTab(id);
                onCloseMobile();
              }}
              className={`flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-blue-600 text-white shadow-sm shadow-blue-950/60'
                  : 'text-slate-300 hover:bg-white/5 hover:text-white'
              }`}
            >
              <span className="flex items-center gap-3">
                <Icon className="h-4 w-4 shrink-0" />
                {label}
              </span>
              {id === 'history' && historyCount > 0 && (
                <span
                  className={`rounded-full px-2 py-0.5 text-[11px] tabular-nums ${
                    isActive ? 'bg-blue-500 text-white' : 'bg-white/10 text-slate-300'
                  }`}
                >
                  {historyCount}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* API Status & Account Footer */}
      <div className="space-y-3 border-t border-white/10 p-4">
        <div className="rounded-xl border border-white/10 bg-[#111C33] p-3.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <span className={`h-2 w-2 shrink-0 rounded-full ${statusConfig.dot}`} />
              <span className={`truncate text-xs font-medium ${statusConfig.text}`}>
                {statusConfig.label}
              </span>
            </div>
            <button
              type="button"
              onClick={onCheckHealth}
              disabled={checkingHealth}
              title="Re-check GET /health"
              aria-label="Re-check backend health"
              className="rounded-md p-1 text-slate-400 transition hover:bg-white/10 hover:text-white disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${checkingHealth ? 'animate-spin' : ''}`} />
            </button>
          </div>
          <div className="mt-2 flex items-center gap-1.5 text-[11px] text-slate-400">
            <Server className="h-3 w-3 shrink-0" />
            <span className="truncate font-mono">{statusConfig.hint}</span>
          </div>
        </div>

        {user && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-white/10 bg-[#111C33]/70 px-3 py-2.5">
            <div className="flex items-center gap-2.5 min-w-0">
              <UserCircle2 className="h-5 w-5 shrink-0 text-blue-300" />
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-white">{user.name}</p>
                <p className="truncate text-[10px] text-slate-400">{user.email}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={onSignOut}
              title="Sign out"
              aria-label="Sign out"
              className="rounded-md p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-white"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop rail */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[80vw] shadow-2xl">{sidebarContent}</aside>
        </div>
      )}
    </>
  );
}
