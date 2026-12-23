export const SAMPLE_EMAILS = [
  {
    id: 'phish-kyc',
    label: 'Phishing (KYC / OTP)',
    badge: 'High Risk',
    subject: 'URGENT: Your bank account has been suspended!!',
    sender: 'SBI Security Alerts <verify-alerts@gmail.com>',
    body: 'Dear Customer, your account will be blocked within 24 hours due to failed KYC. Share your OTP and verify immediately at http://sbi-kyc-verify.xyz/login to avoid suspension.',
  },
  {
    id: 'phish-refund',
    label: 'Shortened Link Lure',
    badge: 'Medium/High',
    subject: 'Final Notice: Claim your failed UPI refund now',
    sender: 'support@refund-alerts-online.top',
    body: 'Dear Valued Customer, an unexpected credit of INR 4,850 failed. Click here within 12 hours and confirm your PIN at http://bit.ly/claim-upi-refund to reactivate your account.',
  },
  {
    id: 'genuine-debit',
    label: 'Genuine Debit Alert',
    badge: 'Likely Genuine',
    subject: 'Your account has been debited',
    sender: 'HDFC Bank <alerts@hdfcbank.com>',
    body: 'INR 1,250.00 has been debited from your A/c XXXX4821 on 23-Dec-2026 towards Grocery Mart. Ref No: TXN987654321. Available balance is INR 14,320.50.',
  },
];

export const INITIAL_MOCK_HISTORY = [
  {
    id: 101,
    subject: 'URGENT: Your bank account has been suspended!!',
    body_preview:
      'Dear Customer, your account will be blocked within 24 hours due to failed KYC. Share your OTP and verify immediately...',
    sender: 'SBI Security Alerts <verify-alerts@gmail.com>',
    prediction: 'FAKE',
    confidence: 0.94,
    risk_score: 94,
    prediction_source: 'mock_data',
    model_version: 'frontend-mock-v1',
    is_demo_fallback: true,
    explanations: [
      {
        feature: 'Sensitive credential request',
        impact: 'High',
        reason: "Email asks for sensitive banking/KYC information ('share your otp', 'failed kyc').",
      },
      {
        feature: 'Suspicious link',
        impact: 'High',
        reason: 'Domain combines bank/security keywords with hyphens and an unencrypted HTTP risky TLD (.xyz).',
      },
      {
        feature: 'Suspicious sender',
        impact: 'High',
        reason: 'Uses free email provider (gmail.com) while claiming to be SBI Security Alerts.',
      },
      {
        feature: 'Urgent language',
        impact: 'High',
        reason: "Urgent account suspension wording detected ('within 24 hours', 'immediately').",
      },
    ],
    indicators: [
      'Sensitive credential or KYC request detected',
      'Suspicious link detected',
      'Suspicious sender domain detected',
      'Urgent language detected',
    ],
    suspicious_phrases: ['share your otp', 'account will be blocked', 'within 24 hours', 'verify immediately', 'dear customer'],
    suspicious_urls: ['http://sbi-kyc-verify.xyz/login (risky TLD, spoofed keywords, HTTP)'],
    sender_warnings: ['Uses free email provider (gmail.com) for a banking message'],
    created_at: '2026-12-23T06:55:00+00:00',
  },
  {
    id: 102,
    subject: 'Your account has been debited',
    body_preview:
      'INR 1,250.00 has been debited from your A/c XXXX4821 on 23-Dec-2026 towards Grocery Mart. Ref No: TXN987654321.',
    sender: 'HDFC Bank <alerts@hdfcbank.com>',
    prediction: 'GENUINE',
    confidence: 0.91,
    risk_score: 9,
    prediction_source: 'mock_data',
    model_version: 'frontend-mock-v1',
    is_demo_fallback: true,
    explanations: [
      {
        feature: 'Legitimate transaction structure',
        impact: 'Low',
        reason: 'Contains masked account number, currency amount, and transaction reference ID without phishing cues.',
      },
    ],
    indicators: ['No major phishing indicators detected'],
    suspicious_phrases: [],
    suspicious_urls: [],
    sender_warnings: [],
    created_at: '2026-12-23T06:40:00+00:00',
  },
  {
    id: 103,
    subject: 'Final Notice: Claim your failed UPI refund now',
    body_preview:
      'Dear Valued Customer, an unexpected credit of INR 4,850 failed. Click here within 12 hours and confirm your PIN...',
    sender: 'support@refund-alerts-online.top',
    prediction: 'FAKE',
    confidence: 0.88,
    risk_score: 88,
    prediction_source: 'mock_data',
    model_version: 'frontend-mock-v1',
    is_demo_fallback: true,
    explanations: [
      {
        feature: 'Sensitive credential request',
        impact: 'High',
        reason: "Email asks to confirm a confidential banking PIN ('confirm your pin').",
      },
      {
        feature: 'Shortened or risky link',
        impact: 'Medium',
        reason: 'URL shortener (bit.ly) hides the real destination of the refund link.',
      },
      {
        feature: 'Suspicious sender',
        impact: 'High',
        reason: 'Sender domain uses a high-risk top-level domain (.top).',
      },
      {
        feature: 'Urgent language',
        impact: 'Medium',
        reason: "Time-pressure phrasing detected ('final notice', 'within 12 hours').",
      },
    ],
    indicators: [
      'Sensitive credential or KYC request detected',
      'Suspicious link detected',
      'Suspicious sender domain detected',
      'Urgent language detected',
    ],
    suspicious_phrases: ['confirm your pin', 'final notice', 'within 12 hours', 'click here'],
    suspicious_urls: ['http://bit.ly/claim-upi-refund (URL shortener, HTTP)'],
    sender_warnings: ['Sender domain (refund-alerts-online.top) uses a high-risk TLD'],
    created_at: '2026-12-23T06:15:00+00:00',
  },
];

/**
 * Offline mock analyzer strictly matching the agreed API contract.
 * Used ONLY when the FastAPI backend is unreachable so the UI remains demonstrable.
 */
export function buildMockAnalysisResponse({ subject, body, sender }) {
  const text = `${subject}\n${body}`.toLowerCase();
  const explanations = [];
  const indicators = [];
  const suspicious_phrases = [];
  const suspicious_urls = [];
  const sender_warnings = [];
  let score = 8;

  const phraseChecks = [
    { re: /\b(otp|pin|cvv|password|kyc)\b/i, feature: 'Sensitive credential request', impact: 'High', pts: 34, ind: 'Sensitive credential or KYC request detected', reason: 'Email asks for OTP, PIN, CVV, password, or KYC verification details.' },
    { re: /\b(suspended|blocked|locked|unauthorized|avoid suspension|legal action)\b/i, feature: 'Account threat language', impact: 'High', pts: 22, ind: 'Threatening account wording detected', reason: 'Threatening language pressures the recipient to act out of fear.' },
    { re: /\b(urgent|immediately|within \d+ hours|final notice|act now|expires today)\b/i, feature: 'Urgent language', impact: 'High', pts: 18, ind: 'Urgent language detected', reason: 'Urgent account verification language detected.' },
    { re: /\b(click here|claim your|unexpected credit|verify your account|reactivate)\b/i, feature: 'Action lure wording', impact: 'Medium', pts: 14, ind: 'Suspicious call-to-action phrase detected', reason: 'Encourages clicking a link or claiming an unexpected reward/refund.' },
    { re: /\b(dear customer|dear valued customer|dear user)\b/i, feature: 'Generic greeting', impact: 'Low', pts: 8, ind: 'Generic greeting detected', reason: 'Uses an impersonal greeting typical of bulk phishing messages.' },
  ];

  for (const check of phraseChecks) {
    const match = text.match(check.re);
    if (match) {
      score += check.pts;
      suspicious_phrases.push(match[0].toLowerCase());
      indicators.push(check.ind);
      explanations.push({ feature: check.feature, impact: check.impact, reason: `${check.reason} (Matched: '${match[0]}')` });
    }
  }

  const urls = `${subject}\n${body}`.match(/https?:\/\/[^\s<>"')]+/gi) || [];
  for (const url of urls) {
    const lower = url.toLowerCase();
    const isRisky =
      lower.startsWith('http://') ||
      /(bit\.ly|tinyurl\.com|t\.co|\.xyz|\.top|\.tk|\.click)/i.test(lower) ||
      /https?:\/\/\d{1,3}(?:\.\d{1,3}){3}/.test(lower);
    if (isRisky) {
      score += 24;
      suspicious_urls.push(`${url} (flagged in offline mock analysis)`);
      if (!indicators.includes('Suspicious link detected')) {
        indicators.push('Suspicious link detected');
        explanations.push({
          feature: 'Suspicious link',
          impact: 'High',
          reason: 'Email contains an unencrypted, shortened, or risky-domain URL.',
        });
      }
    }
  }

  if (sender) {
    if (/@(gmail|yahoo|hotmail|outlook)\.com/i.test(sender) && /\b(bank|sbi|hdfc|icici|axis|alert|security)\b/i.test(`${sender} ${subject} ${body}`)) {
      score += 22;
      const warn = 'Uses a free email provider for a banking/transaction message';
      sender_warnings.push(warn);
      indicators.push('Suspicious sender domain detected');
      explanations.push({ feature: 'Suspicious sender', impact: 'High', reason: warn });
    } else if (/\.(xyz|top|click|tk|ml)(>|\s|$)/i.test(sender)) {
      score += 22;
      const warn = 'Sender domain uses a high-risk top-level domain';
      sender_warnings.push(warn);
      indicators.push('Suspicious sender domain detected');
      explanations.push({ feature: 'Suspicious sender', impact: 'High', reason: warn });
    }
  } else {
    sender_warnings.push('No sender address provided; sender authenticity could not be verified');
    indicators.push('Sender address not provided');
  }

  if (/\b(?:a\/c|account|card)\s*(?:ending in\s*)?(?:x{2,}|\*{2,})?\d{4}\b/i.test(text) && score < 40) {
    score = Math.max(4, score - 8);
  }

  const risk_score = Math.max(0, Math.min(100, Math.round(score)));
  const prediction = risk_score >= 50 ? 'FAKE' : 'GENUINE';
  const confidence = Number(
    Math.min(0.96, Math.max(0.56, 0.56 + (Math.abs(risk_score - 50) / 50) * 0.4)).toFixed(2)
  );

  if (prediction === 'GENUINE' && explanations.length === 0) {
    explanations.push({
      feature: 'Low phishing signal count',
      impact: 'Low',
      reason: 'No suspicious links, urgent threats, or credential requests were detected (offline mock preview).',
    });
    if (indicators.length === 0) {
      indicators.push('No major phishing indicators detected');
    }
  }

  return {
    id: Date.now(),
    prediction,
    confidence,
    risk_score,
    explanations,
    indicators: [...new Set(indicators)],
    prediction_source: 'mock_data',
    model_version: 'frontend-mock-v1',
    is_demo_fallback: true,
    suspicious_phrases: [...new Set(suspicious_phrases)],
    suspicious_urls,
    sender_warnings,
    analyzed_at: new Date().toISOString(),
  };
}
