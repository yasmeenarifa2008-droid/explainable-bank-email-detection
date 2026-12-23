import { getImpactMeta } from '../utils/formatters';

export default function ExplanationCard({ item, index = 0 }) {
  const impactMeta = getImpactMeta(item.impact);

  return (
    <div
      style={{ animationDelay: `${Math.min(index * 55, 280)}ms` }}
      className={`animate-fade-in-up rounded-lg border border-slate-200/80 border-l-4 ${impactMeta.border} bg-white p-3.5 shadow-2xs`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-sm font-semibold text-slate-900">{item.feature}</h4>
        <span
          className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${impactMeta.badge}`}
        >
          {impactMeta.label}
        </span>
      </div>
      <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{item.reason}</p>
      <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
        <div
          className={`h-full rounded-full transition-all duration-500 ${impactMeta.bar}`}
          style={{ width: impactMeta.width }}
        />
      </div>
    </div>
  );
}
