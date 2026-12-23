"""Inference and Logistic Regression coefficient explainability module.

Loads the portable joblib artifact at ml/artifacts/email_classifier.joblib and
provides predict_email(payload) returning the agreed API structure:
{
  "prediction": "FAKE" | "GENUINE",
  "confidence": float,   # Probability of the predicted class (0.0 to 1.0)
  "risk_score": int,     # Probability of FAKE mapped to 0..100
  "explanations": [{"feature": ..., "impact": "High"|"Medium"|"Low", "reason": ...}],
  "indicators": [...]
}

Distinction between confidence and risk_score:
- risk_score = int(round(P(FAKE | email) * 100))
- confidence = round(P(predicted_class | email), 4)
  A clearly GENUINE email therefore has low risk_score (e.g. 8) and high confidence (e.g. 0.92).
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_PATH = PROJECT_ROOT / "ml" / "artifacts" / "email_classifier.joblib"

TOKEN_RE = re.compile(r"(?u)\b[a-zA-Z][a-zA-Z0-9_]+\b")
URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+", re.IGNORECASE)
SUSPICIOUS_URL_RE = re.compile(
    r"(^http://|bit\.ly|tinyurl\.com|t\.co|\.xyz|\.top|\.tk|\.click|https?://\d{1,3}(?:\.\d{1,3}){3})",
    re.IGNORECASE,
)
FREE_EMAIL_RE = re.compile(r"@(gmail|yahoo|hotmail|outlook|protonmail)\.", re.IGNORECASE)

PHRASE_INDICATORS: tuple[tuple[str, str], ...] = (
    (r"\b(otp|pin|cvv|password|passcode|netbanking)\b", "Credential request wording detected"),
    (r"\b(verify|verification|kyc|confirm your account|update your account)\b", "Account verification wording detected"),
    (r"\b(urgent|immediately|within \d+ hours|final notice|act now|expires)\b", "Urgent language detected"),
    (r"\b(suspended|blocked|locked|unauthorized|frozen|deactivated)\b", "Account threat wording detected"),
    (r"\b(click here|click below|claim your|winner|lottery|prize|free)\b", "Suspicious lure phrase detected"),
)


@lru_cache(maxsize=2)
def load_artifact(model_path: str = str(DEFAULT_MODEL_PATH)) -> dict[str, Any]:
    path = Path(model_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Trained model artifact not found at {path}. Run 'python ml/train.py' first."
        )
    artifact = joblib.load(path)
    if not isinstance(artifact, dict) or "vocabulary" not in artifact or "coef" not in artifact:
        raise ValueError(f"Unsupported artifact format in {path}.")
    return artifact


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    exp_z = math.exp(z)
    return exp_z / (1.0 + exp_z)


def _tokenize_ngrams(text: str, stop_words: frozenset[str]) -> list[str]:
    tokens = [tok.lower() for tok in TOKEN_RE.findall(text)]
    filtered = [tok for tok in tokens if tok not in stop_words and len(tok) <= 40]
    bigrams = [f"{filtered[i]} {filtered[i + 1]}" for i in range(len(filtered) - 1)]
    return filtered + bigrams


def _vectorize_single(
    text: str,
    vocab: dict[str, int],
    idf: np.ndarray,
    stop_words: frozenset[str],
) -> dict[int, float]:
    counts = Counter(_tokenize_ngrams(text, stop_words))
    raw: dict[int, float] = {}
    for term, cnt in counts.items():
        col_idx = vocab.get(term)
        if col_idx is not None:
            raw[col_idx] = (1.0 + math.log(cnt)) * float(idf[col_idx])
    if not raw:
        return {}
    norm = math.sqrt(sum(v * v for v in raw.values())) or 1.0
    return {col_idx: val / norm for col_idx, val in raw.items()}


def _impact_from_ratio(ratio: float) -> str:
    if ratio >= 0.60:
        return "High"
    if ratio >= 0.30:
        return "Medium"
    return "Low"


def predict_email(
    payload: dict[str, Any],
    model_path: Path = DEFAULT_MODEL_PATH,
) -> dict[str, Any]:
    """Predict whether an email is FAKE or GENUINE with model-grounded explanations.

    Expected input:
      {"subject": "...", "body": "...", "sender": "optional@example.com"}
    """
    subject = str(payload.get("subject") or "").strip()
    body = str(payload.get("body") or "").strip()
    sender = str(payload.get("sender") or "").strip()

    if not subject and not body:
        raise ValueError("At least 'subject' or 'body' must be provided.")

    parts = [p for p in (subject, body, sender) if p]
    combined_text = "\n".join(parts)

    artifact = load_artifact(str(model_path))
    vocab: dict[str, int] = artifact["vocabulary"]
    idf: np.ndarray = artifact["idf"]
    coef: np.ndarray = artifact["coef"]
    intercept: float = float(artifact["intercept"])
    stop_words: frozenset[str] = frozenset(artifact["stop_words"])
    inv_vocab = {idx: term for term, idx in vocab.items()}

    sparse_vec = _vectorize_single(combined_text, vocab, idf, stop_words)
    logit = intercept + sum(val * float(coef[idx]) for idx, val in sparse_vec.items())
    fake_prob = max(0.0, min(1.0, _sigmoid(logit)))

    prediction = "FAKE" if fake_prob >= 0.5 else "GENUINE"
    risk_score = int(round(fake_prob * 100))
    confidence = round(fake_prob if prediction == "FAKE" else (1.0 - fake_prob), 4)

    # Exact local contribution: tfidf_weight * logistic_regression_coef
    contributions = [
        (inv_vocab[idx], val * float(coef[idx]))
        for idx, val in sparse_vec.items()
        if abs(val * float(coef[idx])) > 1e-6
    ]
    if prediction == "FAKE":
        supporting = sorted([c for c in contributions if c[1] > 0], key=lambda x: x[1], reverse=True)
    else:
        supporting = sorted([c for c in contributions if c[1] < 0], key=lambda x: x[1])

    chosen = supporting[:5] or sorted(contributions, key=lambda x: abs(x[1]), reverse=True)[:5]
    max_abs = max((abs(w) for _, w in chosen), default=1.0) or 1.0

    explanations: list[dict[str, str]] = []
    for term, weight in chosen:
        direction = "FAKE" if weight > 0 else "GENUINE"
        explanations.append(
            {
                "feature": f"Term '{term}'",
                "impact": _impact_from_ratio(abs(weight) / max_abs),
                "reason": (
                    f"Logistic Regression feature '{term}' contributed toward {direction} "
                    f"(local contribution: {weight:+.3f})."
                ),
            }
        )

    indicators: list[str] = []
    lower_text = combined_text.lower()
    for pattern, label in PHRASE_INDICATORS:
        if re.search(pattern, lower_text, flags=re.IGNORECASE):
            indicators.append(label)

    for url in URL_RE.findall(combined_text)[:10]:
        if SUSPICIOUS_URL_RE.search(url):
            indicators.append("Suspicious link detected")
            break

    if sender and FREE_EMAIL_RE.search(sender) and re.search(
        r"\b(bank|sbi|hdfc|icici|axis|account|transaction|alert)\b",
        combined_text,
        flags=re.IGNORECASE,
    ):
        indicators.append("Sender uses a free email provider for banking content")

    if not indicators and prediction == "GENUINE":
        indicators.append("No common phishing text indicators detected")

    return {
        "prediction": prediction,
        "confidence": confidence,
        "risk_score": risk_score,
        "explanations": explanations,
        "indicators": list(dict.fromkeys(indicators)),
    }


if __name__ == "__main__":
    samples = [
        {
            "subject": "URGENT: Your account has been suspended",
            "body": (
                "Dear Customer, unauthorized activity was detected on your bank account. "
                "Verify immediately and share your OTP at http://sbi-kyc-verify.xyz/login "
                "within 24 hours to avoid suspension."
            ),
            "sender": "SBI Alerts <verify-alerts@gmail.com>",
        },
        {
            "subject": "Monthly team meeting schedule",
            "body": (
                "Hi team, attached is the agenda for Thursday's project review at 10:30 AM "
                "in Conference Room B. Please share your status slides before Wednesday evening."
            ),
            "sender": "manager@company.com",
        },
        {
            "subject": "Your account has been debited",
            "body": (
                "INR 1,250.00 has been debited from your A/c XXXX4821 on 23-Dec-2026 "
                "towards Grocery Mart. Ref No: TXN987654321. Available balance is INR 14,320.50."
            ),
            "sender": "HDFC Bank <alerts@hdfcbank.com>",
        },
    ]
    for sample in samples:
        print(f"=== {sample['subject']} ===")
        print(json.dumps(predict_email(sample), indent=2))
