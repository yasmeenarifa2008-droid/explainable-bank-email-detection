import { useEffect } from 'react';
import { X, Mail, UserCheck, Clock } from 'lucide-react';
import ResultPanel from './ResultPanel';
import { formatTimestamp } from '../utils/formatters';

export default function DetailDrawer({ item, onClose }) {
  useEffect(() => {
    if (!item) return undefined;
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [item, onClose]);

  if (!item) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-slate-950/50 backdrop-blur-xs"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Analysis report details"
        className="animate-slide-in-right relative z-10 flex h-full w-full max-w-xl flex-col bg-[#F4F7FB] shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-slate-200 bg-white px-5 py-4">
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-blue-600">
              Scan Report #{item.id}
            </p>
            <h2 className="truncate text-base font-semibold text-slate-900">{item.subject}</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close detail drawer"
            className="rounded-lg border border-slate-200 p-1.5 text-slate-500 hover:bg-slate-50 hover:text-slate-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          <div className="rounded-xl border border-slate-200/80 bg-white p-4 text-xs text-slate-600 space-y-1.5 shadow-xs">
            <p className="flex items-center gap-2">
              <UserCheck className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span className="font-semibold text-slate-800">Sender:</span>
              <span className="truncate">{item.sender || 'Not provided'}</span>
            </p>
            <p className="flex items-center gap-2">
              <Clock className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span className="font-semibold text-slate-800">Analyzed:</span>
              <span>{formatTimestamp(item.created_at || item.analyzed_at)}</span>
            </p>
            {item.body_preview && (
              <div className="pt-2 border-t border-slate-100">
                <p className="flex items-center gap-1.5 font-semibold text-slate-800 mb-1">
                  <Mail className="h-3.5 w-3.5 text-slate-400" />
                  Message Preview
                </p>
                <p className="leading-relaxed text-slate-600">{item.body_preview}</p>
              </div>
            )}
          </div>

          <ResultPanel result={item} compact />
        </div>
      </div>
    </div>
  );
}
