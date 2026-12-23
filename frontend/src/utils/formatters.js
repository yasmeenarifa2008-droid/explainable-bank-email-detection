const EMAIL_ADDR_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
const DISPLAY_EMAIL_RE = /^[^<>]{1,120}<\s*([^<>\s]+)\s*>$/;

export function isValidSenderFormat(value) {
  if (!value || !value.trim()) return true;
  const cleaned = value.trim();
  if (/[\r\n]/.test(cleaned)) return false;
  if (EMAIL_ADDR_RE.test(cleaned)) return true;
  const match = DISPLAY_EMAIL_RE.exec(cleaned);
  return Boolean(match && EMAIL_ADDR_RE.test(match[1].trim()));
}

export function getRiskMeta(score) {
  const safeScore = Math.max(0, Math.min(100, Number(score) || 0));
  if (safeScore >= 75) {
    return {
      label: 'Critical Risk',
      color: '#dc2626',
      track: '#fee2e2',
      badgeClass: 'bg-rose-50 text-rose-700 border-rose-200',
      barClass: 'bg-rose-600',
    };
  }
  if (safeScore >= 50) {
    return {
      label: 'High Risk',
      color: '#ea580c',
      track: '#ffedd5',
      badgeClass: 'bg-orange-50 text-orange-700 border-orange-200',
      barClass: 'bg-orange-500',
    };
  }
  if (safeScore >= 25) {
    return {
      label: 'Moderate Risk',
      color: '#d97706',
      track: '#fef3c7',
      badgeClass: 'bg-amber-50 text-amber-700 border-amber-200',
      barClass: 'bg-amber-500',
    };
  }
  return {
    label: 'Low Risk',
    color: '#059669',
    track: '#d1fae5',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    barClass: 'bg-emerald-600',
  };
}

export function getImpactMeta(impact) {
  switch (String(impact || '').toLowerCase()) {
    case 'high':
      return {
        label: 'High Impact',
        badge: 'bg-rose-50 text-rose-700 border-rose-200',
        bar: 'bg-rose-500',
        width: '100%',
        border: 'border-l-rose-500',
      };
    case 'medium':
      return {
        label: 'Medium Impact',
        badge: 'bg-amber-50 text-amber-700 border-amber-200',
        bar: 'bg-amber-500',
        width: '62%',
        border: 'border-l-amber-500',
      };
    default:
      return {
        label: 'Low Impact',
        badge: 'bg-blue-50 text-blue-700 border-blue-200',
        bar: 'bg-blue-500',
        width: '32%',
        border: 'border-l-blue-500',
      };
  }
}

export function getSourceMeta(source) {
  if (source === 'ml_model') {
    return {
      label: 'ML Model',
      desc: 'Trained model prediction',
      badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      dotClass: 'bg-emerald-500',
    };
  }
  if (source === 'rule_based_demo') {
    return {
      label: 'Rule-Based Demo',
      desc: 'Live backend demo fallback (not trained ML)',
      badgeClass: 'bg-amber-50 text-amber-800 border-amber-200',
      dotClass: 'bg-amber-500',
    };
  }
  return {
    label: 'Offline Mock Data',
    desc: 'Frontend mock fallback (backend unreachable)',
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-300',
    dotClass: 'bg-slate-500',
  };
}

export function formatConfidence(confidence) {
  const numeric = Number(confidence);
  if (Number.isNaN(numeric)) return '0%';
  const pct = numeric <= 1 ? numeric * 100 : numeric;
  return `${Math.round(pct)}%`;
}

export function formatTimestamp(isoString) {
  if (!isoString) return 'Just now';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return 'Recent';
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function escapeRegex(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
