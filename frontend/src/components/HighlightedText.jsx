import { escapeRegex } from '../utils/formatters';

/**
 * Safely highlights matched suspicious phrases using React text nodes and <mark> spans.
 * Never uses dangerouslySetInnerHTML so untrusted email text cannot execute scripts.
 */
export default function HighlightedText({ text = '', phrases = [] }) {
  if (!text) return null;
  const cleaned = [...new Set(phrases.filter((p) => typeof p === 'string' && p.trim().length > 1))]
    .sort((a, b) => b.length - a.length);

  if (cleaned.length === 0) {
    return <span>{text}</span>;
  }

  const pattern = new RegExp(`(${cleaned.map(escapeRegex).join('|')})`, 'gi');
  const lowerSet = new Set(cleaned.map((p) => p.toLowerCase()));
  const parts = text.split(pattern);

  return (
    <>
      {parts.map((part, idx) =>
        lowerSet.has(part.toLowerCase()) ? (
          <mark
            key={`${idx}-${part}`}
            className="rounded bg-rose-100 px-1 py-0.5 font-medium text-rose-900"
          >
            {part}
          </mark>
        ) : (
          <span key={idx}>{part}</span>
        )
      )}
    </>
  );
}
