import {
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  Sparkles,
  Link2,
  MailWarning,
  MessageSquareWarning,
  Info,
  RefreshCw,
} from 'lucide-react';
import RiskGauge from './RiskGauge';
import ExplanationCard from './ExplanationCard';
import HighlightedText from './HighlightedText';
import { formatConfidence, getSourceMeta } from '../utils/formatters';

export default function ResultPanel({
  result,
  loading,
  error,
  onRetry,
  analyzedInput,
  compact = false,
}) {
  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200/80 bg-white p-6 shadow-xs">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
            <Sparkles className="h-5 w-5 animate-pulse" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Analyzing Email Signals...</h3>
            <p className="text-xs text-slate-500">
              Checking wording, URLs, sender reputation cues, and building explanations.
            </p>
          </div>
        </div>
        <div className="mt-6 space-y-3">
          <div className="skeleton-shimmer h-28 w-full rounded-xl" />
          <div className="skeleton-shimmer h-16 w-full rounded-lg" />
          <div className="skeleton-shimmer h-16 w-full rounded-lg" />
          <div className="skeleton-shimmer h-12 w-4/5 rounded-lg" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-6">
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-semibold text-rose-900">Analysis Failed</h3>
            <p className="mt-1 text-xs leading-relaxed text-rose-700">{error}</p>
            {onRetry && (
              <button
                type="button"
                onClick={onRetry}
                className="mt-4 inline-flex items-center gap-1.5 rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-50"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Try Again
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="flex min-h-[420px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
        <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#0B1221] text-blue-400 shadow-lg shadow-slate-900/10">
          <ShieldCheck className="h-7 w-7" />
        </div>
        <h3 className="mt-4 text-base font-semibold text-slate-900">
          Ready for Explainable Analysis
        </h3>
        <p className="mt-1.5 max-w-sm text-xs leading-relaxed text-slate-500">
          Paste a bank transaction email on the left or pick a sample scenario, then click{' '}
          <span className="font-semibold text-slate-700">Analyse Email</span> to see its risk
          score, verdict, and plain-English reasoning.
        </p>
        <div className="mt-6 grid w-full max-w-sm grid-cols-3 gap-2 text-center">
          {['Risk Gauge', 'XAI Reasons', 'URL Checks'].map((item) => (
            <div
              key={item}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-2 text-[11px] font-medium text-slate-600"
            >
              {item}
            </div>
          ))}
        </div>
      </div>
    );
  }

  const isFake = result.prediction === 'FAKE';
  const sourceMeta = getSourceMeta(result.prediction_source);
  const explanations = Array.isArray(result.explanations) ? result.explanations : [];
  const indicators = Array.isArray(result.indicators) ? result.indicators : [];
  const suspiciousPhrases = Array.isArray(result.suspicious_phrases) ? result.suspicious_phrases : [];
  const suspiciousUrls = Array.isArray(result.suspicious_urls) ? result.suspicious_urls : [];
  const senderWarnings = Array.isArray(result.sender_warnings) ? result.sender_warnings : [];

  return (
    <div className="space-y-4 animate-fade-in-up">
      {/* Verdict & Risk Gauge */}
      <div
        className={`overflow-hidden rounded-xl border bg-white shadow-xs ${
          isFake ? 'border-rose-200' : 'border-emerald-200'
        }`}
      >
        <div
          className={`flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-white ${
            isFake ? 'bg-gradient-to-r from-[#0B1221] via-rose-950 to-rose-900' : 'bg-gradient-to-r from-[#0B1221] via-emerald-950 to-emerald-900'
          }`}
        >
          <div className="flex items-center gap-2.5">
            {isFake ? (
              <ShieldAlert className="h-5 w-5 text-rose-300" />
            ) : (
              <ShieldCheck className="h-5 w-5 text-emerald-300" />
            )}
            <span className="text-sm font-semibold tracking-wide">
              Classification: {result.prediction}
            </span>
          </div>
          <span
            title={sourceMeta.desc}
            className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-2.5 py-0.5 text-[11px] font-medium text-white backdrop-blur-xs"
          >
            <span className={`h-1.5 w-1.5 rounded-full ${sourceMeta.dotClass}`} />
            {sourceMeta.label}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-5 p-5 sm:grid-cols-[auto_1fr] sm:items-center">
          <div className="flex justify-center">
            <RiskGauge score={result.risk_score} size={compact ? 128 : 148} />
          </div>

          <div className="space-y-4">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                Verdict Summary
              </p>
              <p className="mt-1 text-sm leading-relaxed text-slate-700">
                {isFake
                  ? 'This email exhibits strong indicators of a fraudulent or phishing bank alert. Do not click links or share OTP/PIN details.'
                  : 'This email shows low phishing risk based on available signals. Always verify unexpected transactions through your official banking app.'}
              </p>
            </div>

            <div>
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-slate-600">Prediction Confidence</span>
                <span className="font-bold text-slate-900 tabular-nums">
                  {formatConfidence(result.confidence)}
                </span>
              </div>
              <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full transition-all duration-700 ${
                    isFake ? 'bg-rose-600' : 'bg-emerald-600'
                  }`}
                  style={{ width: formatConfidence(result.confidence) }}
                />
              </div>
            </div>

            {result.prediction_source !== 'ml_model' && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/80 px-3 py-2 text-[11px] text-amber-900">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                <span>
                  {result.prediction_source === 'mock_data'
                    ? 'Backend unreachable — displaying offline mock preview matching the API contract.'
                    : 'Live backend rule-based demo classifier is active until the trained ML artifact is integrated.'}
                </span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Explainable AI Section */}
      <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs">
        <div className="mb-3.5 flex items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">
              Explainable AI — Why This Verdict?
            </h3>
            <p className="text-xs text-slate-500">
              Key features ranked by their impact on the classification decision.
            </p>
          </div>
          <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-[11px] font-semibold text-blue-700 tabular-nums">
            {explanations.length} {explanations.length === 1 ? 'Reason' : 'Reasons'}
          </span>
        </div>

        {explanations.length === 0 ? (
          <p className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500">
            No detailed explanation entries were returned for this email.
          </p>
        ) : (
          <div className="space-y-2.5">
            {explanations.map((item, idx) => (
              <ExplanationCard key={`${item.feature}-${idx}`} item={item} index={idx} />
            ))}
          </div>
        )}
      </div>

      {/* Indicators & Detailed Evidence */}
      <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs">
        <h3 className="text-sm font-semibold text-slate-900">Suspicious Indicators</h3>

        {indicators.length > 0 ? (
          <div className="mt-3 flex flex-wrap gap-2">
            {indicators.map((ind, idx) => (
              <span
                key={`${ind}-${idx}`}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                  /no major|low phishing/i.test(ind)
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                    : /not provided/i.test(ind)
                    ? 'border-slate-200 bg-slate-50 text-slate-600'
                    : 'border-rose-200 bg-rose-50 text-rose-700'
                }`}
              >
                <AlertTriangle className="h-3 w-3 shrink-0" />
                {ind}
              </span>
            ))}
          </div>
        ) : (
          <p className="mt-2 text-xs text-slate-500">No suspicious indicators reported.</p>
        )}

        {(suspiciousPhrases.length > 0 || suspiciousUrls.length > 0 || senderWarnings.length > 0) && (
          <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
            {suspiciousPhrases.length > 0 && (
              <div>
                <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                  <MessageSquareWarning className="h-3.5 w-3.5 text-rose-600" />
                  Matched Suspicious Phrases
                </p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {suspiciousPhrases.map((phrase, idx) => (
                    <code
                      key={`${phrase}-${idx}`}
                      className="rounded bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-800 border border-rose-100"
                    >
                      {phrase}
                    </code>
                  ))}
                </div>
              </div>
            )}

            {suspiciousUrls.length > 0 && (
              <div>
                <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                  <Link2 className="h-3.5 w-3.5 text-orange-600" />
                  Flagged URLs (Rendered as Non-Clickable Text)
                </p>
                <ul className="mt-1.5 space-y-1">
                  {suspiciousUrls.map((url, idx) => (
                    <li
                      key={`${url}-${idx}`}
                      className="break-all rounded-md border border-orange-100 bg-orange-50/70 px-2.5 py-1.5 font-mono text-[11px] text-orange-900"
                    >
                      {url}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {senderWarnings.length > 0 && (
              <div>
                <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                  <MailWarning className="h-3.5 w-3.5 text-amber-600" />
                  Sender Warnings
                </p>
                <ul className="mt-1.5 space-y-1">
                  {senderWarnings.map((warning, idx) => (
                    <li
                      key={`${warning}-${idx}`}
                      className="rounded-md border border-amber-100 bg-amber-50/70 px-2.5 py-1.5 text-xs text-amber-900"
                    >
                      {warning}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Safe Plain-Text Highlight Preview */}
      {analyzedInput?.body && suspiciousPhrases.length > 0 && !compact && (
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <h3 className="text-sm font-semibold text-slate-900">Highlighted Email Evidence</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Plain-text preview highlighting flagged wording safely (HTML is never executed).
          </p>
          <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs leading-relaxed text-slate-700 whitespace-pre-wrap break-words">
            <p className="mb-1.5 font-semibold text-slate-900">
              Subject: <HighlightedText text={analyzedInput.subject} phrases={suspiciousPhrases} />
            </p>
            <HighlightedText text={analyzedInput.body} phrases={suspiciousPhrases} />
          </div>
        </div>
      )}
    </div>
  );
}
