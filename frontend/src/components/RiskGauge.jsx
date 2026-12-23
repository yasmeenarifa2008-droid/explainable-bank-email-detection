import { getRiskMeta } from '../utils/formatters';

export default function RiskGauge({ score = 0, size = 148 }) {
  const clamped = Math.max(0, Math.min(100, Number(score) || 0));
  const strokeWidth = 12;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;
  const meta = getRiskMeta(clamped);

  return (
    <div className="flex flex-col items-center">
      <div className="relative" style={{ width: size, height: size }}>
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          className="-rotate-90"
          role="img"
          aria-label={`Risk score ${clamped} out of 100 (${meta.label})`}
        >
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={meta.track}
            strokeWidth={strokeWidth}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={meta.color}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            className="transition-all duration-700 ease-out"
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-bold tracking-tight text-slate-900 tabular-nums">
            {clamped}
          </span>
          <span className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
            / 100 Risk
          </span>
        </div>
      </div>
      <span
        className={`mt-2.5 inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${meta.badgeClass}`}
      >
        {meta.label}
      </span>
    </div>
  );
}
