import {
  ShieldCheck,
  ShieldAlert,
  ShieldQuestion,
  AlertTriangle,
  Sparkles,
  Link2,
  MailWarning,
  MessageSquareWarning,
  Info,
  RefreshCw,
  CheckCircle2,
  Landmark,
  Cpu,
  ListChecks,
} from 'lucide-react';
import RiskGauge from './RiskGauge';
import ExplanationCard from './ExplanationCard';
import HighlightedText from './HighlightedText';
import { formatConfidence, getSourceMeta } from '../utils/formatters';

const CONTEXT_LABELS = {
  debit: 'Debit Notification',
  credit: 'Credit Notification',
  payment_confirmation: 'Payment Confirmation',
  transaction_failure: 'Transaction Failure',
  statement_notification: 'Statement Notification',
  account_verification: 'Account Verification',
  general: 'General Email',
};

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

  const verdict = result.final_assessment || result.prediction;
  const isFake = verdict === 'FAKE';
  const isUncertain = verdict === 'UNCERTAIN';
  const sourceMeta = getSourceMeta(result.prediction_source);
  const explanations = Array.isArray(result.explanations) ? result.explanations : [];
  const heuristicExplanations = Array.isArray(result.heuristic_explanations)
    ? result.heuristic_explanations
    : explanations.filter((e) => e.source !== 'ml_model');
  const modelExplanations = result.model_explanations || {};
  const posTerms = Array.isArray(modelExplanations.positive_fake_contributions)
    ? modelExplanations.positive_fake_contributions
    : [];
  const negTerms = Array.isArray(modelExplanations.negative_genuine_contributions)
    ? modelExplanations.negative_genuine_contributions
    : [];
  const indicators = Array.isArray(result.indicators) ? result.indicators : [];
  const suspiciousPhrases = Array.isArray(result.suspicious_phrases) ? result.suspicious_phrases : [];
  const suspiciousUrls = Array.isArray(result.suspicious_urls) ? result.suspicious_urls : [];
  const senderWarnings = Array.isArray(result.sender_warnings) ? result.sender_warnings : [];
  const uncertaintyReasons = Array.isArray(result.uncertainty_reasons) ? result.uncertainty_reasons : [];
  const safetyRecommendations = Array.isArray(result.safety_recommendations)
    ? result.safety_recommendations
    : [];
  const txContext = result.transaction_context || {};
  const urlAnalysis = result.url_analysis || {};
  const urlFindings = Array.isArray(urlAnalysis.findings) ? urlAnalysis.findings : [];
  const riskScoreValue =
    typeof result.security_risk_score === 'number'
      ? result.security_risk_score
      : result.risk_score;
  const modelConfidenceValue =
    typeof result.model_confidence === 'number' ? result.model_confidence : result.confidence;
  const modelPredLabel = result.model_prediction || result.prediction;

  const bannerGradient = isFake
    ? 'bg-gradient-to-r from-[#0B1221] via-rose-950 to-rose-900'
    : isUncertain
    ? 'bg-gradient-to-r from-[#0B1221] via-amber-950 to-amber-900'
    : 'bg-gradient-to-r from-[#0B1221] via-emerald-950 to-emerald-900';
  const cardBorder = isFake
    ? 'border-rose-200'
    : isUncertain
    ? 'border-amber-200'
    : 'border-emerald-200';

  const structuredEvidence = txContext.structured_evidence || {};
  const evidenceChips = [
    structuredEvidence.has_masked_account && 'Masked Account',
    structuredEvidence.has_txn_reference && 'Reference / Txn ID',
    structuredEvidence.has_currency_amount && 'Currency Amount',
    structuredEvidence.has_balance_mention && 'Balance Mention',
    structuredEvidence.has_direct_channel_guidance && 'Official Channel Guidance',
    structuredEvidence.has_safety_advisory && 'Anti-Phishing Disclaimer',
  ].filter(Boolean);

  return (
    <div className="space-y-4 animate-fade-in-up">
      {/* Verdict & Separated Risk / ML Metrics */}
      <div className={`overflow-hidden rounded-xl border bg-white shadow-xs ${cardBorder}`}>
        <div className={`flex flex-wrap items-center justify-between gap-2 px-5 py-3 text-white ${bannerGradient}`}>
          <div className="flex items-center gap-2.5">
            {isFake ? (
              <ShieldAlert className="h-5 w-5 text-rose-300" />
            ) : isUncertain ? (
              <ShieldQuestion className="h-5 w-5 text-amber-300" />
            ) : (
              <ShieldCheck className="h-5 w-5 text-emerald-300" />
            )}
            <span className="text-sm font-semibold tracking-wide">
              Final Assessment: {verdict}
              {isUncertain ? ' — Manual Verification Required' : ''}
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
          <div className="flex flex-col items-center">
            <RiskGauge score={riskScoreValue} size={compact ? 128 : 148} />
            <span className="mt-1 text-[10px] font-medium uppercase tracking-wider text-slate-400">
              Security Risk Score
            </span>
          </div>

          <div className="space-y-4">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                Verdict Summary
              </p>
              <p className="mt-1 text-sm leading-relaxed text-slate-700">
                {isFake
                  ? 'Strong indicators of a fraudulent or phishing bank alert were detected. Do not click links or share OTP/PIN details.'
                  : isUncertain
                  ? 'Signals are insufficient or conflict with routine banking context. Verify this transaction manually via official bank channels.'
                  : 'Low phishing risk detected based on available signals. Always verify unexpected transactions through your official banking app.'}
              </p>
            </div>

            {/* Distinct ML vs Heuristic Metrics */}
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  ML Prediction
                </p>
                <p className="mt-0.5 text-sm font-bold text-slate-900">{modelPredLabel}</p>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  ML Confidence
                </p>
                <p className="mt-0.5 text-sm font-bold text-slate-900 tabular-nums">
                  {formatConfidence(modelConfidenceValue)}
                </p>
              </div>
              <div className="col-span-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 sm:col-span-1">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Heuristic Risk
                </p>
                <p className="mt-0.5 text-sm font-bold text-slate-900 tabular-nums">
                  {riskScoreValue}/100
                </p>
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-slate-600">
                  Model Confidence ({modelPredLabel})
                </span>
                <span className="font-bold text-slate-900 tabular-nums">
                  {formatConfidence(modelConfidenceValue)}
                  {typeof result.model_fake_probability === 'number'
                    ? ` · P(FAKE) ${formatConfidence(result.model_fake_probability)}`
                    : ''}
                </span>
              </div>
              <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full transition-all duration-700 ${
                    modelPredLabel === 'FAKE'
                      ? 'bg-rose-600'
                      : modelPredLabel === 'UNCERTAIN'
                      ? 'bg-amber-500'
                      : 'bg-emerald-600'
                  }`}
                  style={{ width: formatConfidence(modelConfidenceValue) }}
                />
              </div>
            </div>

            {uncertaintyReasons.length > 0 && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900 space-y-1">
                <p className="font-semibold flex items-center gap-1.5">
                  <ShieldQuestion className="h-4 w-4 shrink-0 text-amber-600" />
                  Why Manual Verification Is Required
                </p>
                {uncertaintyReasons.map((reason, idx) => (
                  <p key={idx} className="leading-relaxed text-amber-800">
                    {reason}
                  </p>
                ))}
              </div>
            )}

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

      {/* Banking Context Detection */}
      {(txContext.primary_context || evidenceChips.length > 0) && (
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Landmark className="h-4 w-4 text-blue-600" />
              Banking Context Detection
            </h3>
            <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-[11px] font-semibold text-blue-700">
              {CONTEXT_LABELS[txContext.primary_context] || txContext.primary_context || 'General'}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Neutral banking terminology alone is not treated as phishing evidence.
          </p>

          {evidenceChips.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {evidenceChips.map((chip) => (
                <span
                  key={chip}
                  className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-700"
                >
                  <CheckCircle2 className="h-3 w-3" />
                  {chip}
                </span>
              ))}
            </div>
          )}

          {Array.isArray(txContext.detected_contexts) && txContext.detected_contexts.length > 1 && (
            <p className="mt-2.5 text-[11px] text-slate-500">
              All detected contexts:{' '}
              {txContext.detected_contexts.map((c) => CONTEXT_LABELS[c] || c).join(', ')}
            </p>
          )}
        </div>
      )}

      {/* Separated URL Analysis */}
      <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Link2 className="h-4 w-4 text-orange-600" />
            URL Structure Analysis
          </h3>
          <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700">
            Separate from ML Prediction
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Static offline inspection only (IP hosts, shorteners, risky TLDs, lookalikes). URLs are
          never clicked or fetched.
        </p>

        {urlFindings.length > 0 ? (
          <div className="mt-3 space-y-2.5">
            {urlFindings.map((finding, idx) => {
              const lvlClass =
                finding.risk_level === 'High'
                  ? 'border-rose-200 bg-rose-50/60'
                  : finding.risk_level === 'Medium'
                  ? 'border-amber-200 bg-amber-50/60'
                  : 'border-slate-200 bg-slate-50';
              const badgeClass =
                finding.risk_level === 'High'
                  ? 'bg-rose-100 text-rose-800'
                  : finding.risk_level === 'Medium'
                  ? 'bg-amber-100 text-amber-800'
                  : 'bg-slate-200 text-slate-700';
              return (
                <div key={`${finding.url}-${idx}`} className={`rounded-lg border p-3 ${lvlClass}`}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <code className="break-all font-mono text-[11px] font-semibold text-slate-900">
                      {finding.url}
                    </code>
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${badgeClass}`}>
                      {finding.risk_level} Structural Risk
                    </span>
                  </div>
                  <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-xs text-slate-700">
                    {(finding.evidence || []).map((ev, eIdx) => (
                      <li key={eIdx}>{ev}</li>
                    ))}
                  </ul>
                </div>
              );
            })}
          </div>
        ) : suspiciousUrls.length > 0 ? (
          <ul className="mt-3 space-y-1">
            {suspiciousUrls.map((url, idx) => (
              <li
                key={`${url}-${idx}`}
                className="break-all rounded-md border border-orange-100 bg-orange-50/70 px-2.5 py-1.5 font-mono text-[11px] text-orange-900"
              >
                {url}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
            No URLs were found in this email.
          </p>
        )}
      </div>

      {/* Explainable Risk Breakdown (Model-Based vs Rule-Based Separated) */}
      <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs space-y-5">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">
            Explainable Risk Breakdown
          </h3>
          <p className="text-xs text-slate-500">
            Transparent separation between ML word-weight contributions and rule-based security
            indicators.
          </p>
        </div>

        {/* Model-Based Explanations */}
        {(posTerms.length > 0 || negTerms.length > 0) && (
          <div className="rounded-lg border border-blue-100 bg-blue-50/40 p-4 space-y-3">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-slate-900">
              <Cpu className="h-3.5 w-3.5 text-blue-600" />
              Model-Based Feature Contributions (TF-IDF + Logistic Regression)
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <p className="mb-1.5 text-[11px] font-semibold text-rose-700">
                  Pushed Toward FAKE (+)
                </p>
                {posTerms.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {posTerms.map((item, idx) => (
                      <span
                        key={`pos-${item.feature}-${idx}`}
                        title={item.reason}
                        className="inline-flex items-center gap-1 rounded-md border border-rose-200 bg-white px-2 py-0.5 text-[11px] font-medium text-rose-800"
                      >
                        {item.feature}
                        <span className="font-mono text-[10px] text-rose-600">
                          +{Number(item.contribution).toFixed(2)}
                        </span>
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-[11px] text-slate-500">No strong FAKE-leaning words.</p>
                )}
              </div>

              <div>
                <p className="mb-1.5 text-[11px] font-semibold text-emerald-700">
                  Pushed Toward GENUINE (-)
                </p>
                {negTerms.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {negTerms.map((item, idx) => (
                      <span
                        key={`neg-${item.feature}-${idx}`}
                        title={item.reason}
                        className="inline-flex items-center gap-1 rounded-md border border-emerald-200 bg-white px-2 py-0.5 text-[11px] font-medium text-emerald-800"
                      >
                        {item.feature}
                        <span className="font-mono text-[10px] text-emerald-600">
                          {Number(item.contribution).toFixed(2)}
                        </span>
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-[11px] text-slate-500">No strong GENUINE-leaning words.</p>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Rule-Based / Heuristic Explanations */}
        <div>
          <p className="mb-2.5 flex items-center gap-1.5 text-xs font-semibold text-slate-900">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
            Rule-Based Security Indicators & Reasons
          </p>
          {heuristicExplanations.length === 0 ? (
            <p className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500">
              No rule-based phishing indicators triggered for this email.
            </p>
          ) : (
            <div className="space-y-2.5">
              {heuristicExplanations.map((item, idx) => (
                <ExplanationCard key={`${item.feature}-${idx}`} item={item} index={idx} />
              ))}
            </div>
          )}
        </div>

        {/* Indicator Pills & Details */}
        {indicators.length > 0 && (
          <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
            {indicators.map((ind, idx) => (
              <span
                key={`${ind}-${idx}`}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                  /no phishing|no major|low phishing/i.test(ind)
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                    : /manual verification|not provided/i.test(ind)
                    ? 'border-amber-200 bg-amber-50 text-amber-800'
                    : 'border-rose-200 bg-rose-50 text-rose-700'
                }`}
              >
                <AlertTriangle className="h-3 w-3 shrink-0" />
                {ind}
              </span>
            ))}
          </div>
        )}

        {(suspiciousPhrases.length > 0 || senderWarnings.length > 0) && (
          <div className="space-y-3 border-t border-slate-100 pt-3">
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
                      className="rounded border border-rose-100 bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-800"
                    >
                      {phrase}
                    </code>
                  ))}
                </div>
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

      {/* User Safety Recommendations */}
      {safetyRecommendations.length > 0 && (
        <div
          className={`rounded-xl border p-5 shadow-xs ${
            isFake
              ? 'border-rose-200 bg-rose-50/50'
              : isUncertain
              ? 'border-amber-200 bg-amber-50/50'
              : 'border-emerald-200 bg-emerald-50/40'
          }`}
        >
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <ListChecks className="h-4 w-4 text-blue-600" />
            User Safety Recommendations
          </h3>
          <ul className="mt-3 space-y-2">
            {safetyRecommendations.map((tip, idx) => (
              <li key={idx} className="flex items-start gap-2 text-xs leading-relaxed text-slate-700">
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-600" />
                <span>{tip}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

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
