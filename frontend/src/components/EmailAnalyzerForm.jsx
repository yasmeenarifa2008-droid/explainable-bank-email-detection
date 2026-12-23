import { useState } from 'react';
import { Mail, FileText, UserCheck, Search, RotateCcw, Lock } from 'lucide-react';
import { SAMPLE_EMAILS } from '../data/mockData';
import { isValidSenderFormat } from '../utils/formatters';

export default function EmailAnalyzerForm({
  formValues,
  onChange,
  onSubmit,
  onReset,
  loading,
}) {
  const [validationErrors, setValidationErrors] = useState({});

  const handleField = (field) => (event) => {
    const value = event.target.value;
    onChange({ ...formValues, [field]: value });
    if (validationErrors[field]) {
      setValidationErrors((prev) => ({ ...prev, [field]: '' }));
    }
  };

  const handleLoadSample = (sample) => {
    onChange({
      subject: sample.subject,
      sender: sample.sender,
      body: sample.body,
    });
    setValidationErrors({});
  };

  const handleFormSubmit = (event) => {
    event.preventDefault();
    const nextErrors = {};

    if (!formValues.subject.trim()) {
      nextErrors.subject = 'Please enter the email subject line.';
    } else if (/[\r\n]/.test(formValues.subject)) {
      nextErrors.subject = 'Subject must be a single line.';
    }

    if (!formValues.body.trim()) {
      nextErrors.body = 'Please paste the email body to analyze.';
    }

    if (formValues.sender.trim() && !isValidSenderFormat(formValues.sender)) {
      nextErrors.sender = "Use 'alerts@example.com' or 'Bank Name <alerts@example.com>'.";
    }

    setValidationErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    onSubmit(formValues);
  };

  return (
    <form
      onSubmit={handleFormSubmit}
      className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-xs sm:p-6"
      noValidate
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Inspect Transaction Email</h2>
          <p className="text-xs text-slate-500">
            Enter the subject, message body, and optional sender address.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setValidationErrors({});
            onReset();
          }}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Clear
        </button>
      </div>

      {/* Quick Demo Presets */}
      <div className="mt-4">
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
          Load Sample Scenario
        </p>
        <div className="flex flex-wrap gap-2">
          {SAMPLE_EMAILS.map((sample) => (
            <button
              key={sample.id}
              type="button"
              onClick={() => handleLoadSample(sample)}
              className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 transition hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700"
            >
              {sample.label}
            </button>
          ))}
        </div>
      </div>

      {/* Sender */}
      <div className="mt-5 space-y-4">
        <div>
          <label
            htmlFor="email-sender"
            className="mb-1.5 flex items-center justify-between text-xs font-semibold text-slate-700"
          >
            <span className="flex items-center gap-1.5">
              <UserCheck className="h-3.5 w-3.5 text-slate-400" />
              Sender Address
            </span>
            <span className="font-normal text-slate-400">Optional</span>
          </label>
          <input
            id="email-sender"
            type="text"
            value={formValues.sender}
            onChange={handleField('sender')}
            placeholder="e.g. alerts@example.com or HDFC Bank <alerts@hdfcbank.com>"
            className={`w-full rounded-lg border px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 ${
              validationErrors.sender
                ? 'border-rose-400 bg-rose-50/40 focus:ring-rose-200'
                : 'border-slate-300 bg-white focus:border-blue-500 focus:ring-blue-100'
            }`}
          />
          {validationErrors.sender && (
            <p className="mt-1 text-xs text-rose-600">{validationErrors.sender}</p>
          )}
        </div>

        {/* Subject */}
        <div>
          <label
            htmlFor="email-subject"
            className="mb-1.5 flex items-center justify-between text-xs font-semibold text-slate-700"
          >
            <span className="flex items-center gap-1.5">
              <Mail className="h-3.5 w-3.5 text-slate-400" />
              Subject <span className="text-rose-500">*</span>
            </span>
            <span className="font-normal text-slate-400 tabular-nums">
              {formValues.subject.length}/500
            </span>
          </label>
          <input
            id="email-subject"
            type="text"
            maxLength={500}
            value={formValues.subject}
            onChange={handleField('subject')}
            placeholder="e.g. Your account has been debited"
            className={`w-full rounded-lg border px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 ${
              validationErrors.subject
                ? 'border-rose-400 bg-rose-50/40 focus:ring-rose-200'
                : 'border-slate-300 bg-white focus:border-blue-500 focus:ring-blue-100'
            }`}
          />
          {validationErrors.subject && (
            <p className="mt-1 text-xs text-rose-600">{validationErrors.subject}</p>
          )}
        </div>

        {/* Body */}
        <div>
          <label
            htmlFor="email-body"
            className="mb-1.5 flex items-center justify-between text-xs font-semibold text-slate-700"
          >
            <span className="flex items-center gap-1.5">
              <FileText className="h-3.5 w-3.5 text-slate-400" />
              Email Body <span className="text-rose-500">*</span>
            </span>
            <span className="font-normal text-slate-400 tabular-nums">
              {formValues.body.length.toLocaleString()}/20,000
            </span>
          </label>
          <textarea
            id="email-body"
            rows={8}
            maxLength={20000}
            value={formValues.body}
            onChange={handleField('body')}
            placeholder="Paste the transaction notification text here..."
            className={`w-full resize-y rounded-lg border px-3.5 py-2.5 text-sm leading-relaxed text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 ${
              validationErrors.body
                ? 'border-rose-400 bg-rose-50/40 focus:ring-rose-200'
                : 'border-slate-300 bg-white focus:border-blue-500 focus:ring-blue-100'
            }`}
          />
          {validationErrors.body && (
            <p className="mt-1 text-xs text-rose-600">{validationErrors.body}</p>
          )}
        </div>
      </div>

      {/* Submit */}
      <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="flex items-center gap-1.5 text-[11px] text-slate-500">
          <Lock className="h-3.5 w-3.5 shrink-0 text-slate-400" />
          Email content is analyzed safely as untrusted plain text.
        </p>

        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-blue-900/20 transition hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-300 disabled:cursor-not-allowed disabled:opacity-65"
        >
          {loading ? (
            <>
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
              Analysing...
            </>
          ) : (
            <>
              <Search className="h-4 w-4" />
              Analyse Email
            </>
          )}
        </button>
      </div>
    </form>
  );
}
