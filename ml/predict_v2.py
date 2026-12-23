"""Explainable prediction engine (v2) separating ML signals from security heuristics.

Key improvements over ml/predict.py (which remains preserved unchanged):
- Keeps four fields strictly distinct:
    * model_prediction       : Raw classifier class ("FAKE" | "GENUINE" | "UNCERTAIN")
    * model_confidence       : Calibrated probability of the model's predicted class (0..1)
    * security_risk_score    : Independent heuristic security risk score (0..100)
    * final_assessment       : Reliability-aware verdict ("FAKE" | "GENUINE" | "UNCERTAIN")
- Never whitelists bank names or sender addresses to force GENUINE.
- Separates model_explanations (positive FAKE & negative GENUINE Logistic Regression
  contributions) from heuristic_explanations (transaction context, URL structure,
  coercive credential requests vs safety advisories, sender checks).
- Returns UNCERTAIN honestly when model confidence is insufficient or when general
  NLP text features strongly conflict with clean banking transaction context.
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

from context_analyzer import analyze_transaction_context
from url_analyzer import analyze_urls

PROJECT_ROOT = Path(__file__).resolve().parents[1]
V2_MODEL_PATH = PROJECT_ROOT / "ml" / "artifacts" / "email_classifier_v2.joblib"
V1_MODEL_PATH = PROJECT_ROOT / "ml" / "artifacts" / "email_classifier.joblib"

TOKEN_RE = re.compile(r"(?u)\b[a-zA-Z][a-zA-Z0-9_]+\b")
CHAR_SPACE_RE = re.compile(r"\s+")
FREE_EMAIL_RE = re.compile(
    r"@(gmail|yahoo|hotmail|outlook|live|protonmail|proton|icloud|yandex|rediffmail)\.",
    re.IGNORECASE,
)
SUSPICIOUS_SENDER_TLD_RE = re.compile(
    r"\.(xyz|top|click|loan|work|zip|tk|ml|ga|cf|gq|buzz|rest|support|cam)(?:>|\s|$)",
    re.IGNORECASE,
)
DISPLAY_NAME_EMAIL_RE = re.compile(r"^([^<>]{1,120})<\s*([^<>\s]+)\s*>$")
SENDER_BANK_RE = re.compile(r"\b(bank|hdfc|sbi|icici|axis|kotak|citi|hsbc|chase|security|alerts?)\b", re.IGNORECASE)

UNCERTAIN_CONF_LOW = 0.62


@lru_cache(maxsize=4)
def load_artifact(model_path: str) -> dict[str, Any]:
    path = Path(model_path)
    if not path.exists():
        raise FileNotFoundError(f"Model artifact not found at {path}.")
    return joblib.load(path)


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    exp_z = math.exp(z)
    return exp_z / (1.0 + exp_z)


def _tokenize_word_ngrams(text: str, stop_words: frozenset[str]) -> list[str]:
    tokens = [tok.lower() for tok in TOKEN_RE.findall(text)]
    filtered = [tok for tok in tokens if tok not in stop_words and len(tok) <= 40]
    bigrams = [f"{filtered[i]} {filtered[i + 1]}" for i in range(len(filtered) - 1)]
    return filtered + bigrams


def _char_wb_ngrams(text: str, min_n: int = 3, max_n: int = 5) -> list[str]:
    cleaned = CHAR_SPACE_RE.sub(" ", text.lower()).strip()
    grams: list[str] = []
    for word in cleaned.split(" ")[:350]:
        if not word:
            continue
        padded = f" {word} "
        wlen = len(padded)
        for n in range(min_n, max_n + 1):
            if wlen >= n:
                for i in range(wlen - n + 1):
                    grams.append(padded[i : i + n])
    return grams


def _vectorize_block(tokens: list[str], vocab: dict[str, int], idf: np.ndarray) -> dict[int, float]:
    counts = Counter(tokens)
    raw: dict[int, float] = {}
    for term, cnt in counts.items():
        col_idx = vocab.get(term)
        if col_idx is not None:
            raw[col_idx] = (1.0 + math.log(cnt)) * float(idf[col_idx])
    if not raw:
        return {}
    norm = math.sqrt(sum(v * v for v in raw.values())) or 1.0
    return {col_idx: val / norm for col_idx, val in raw.items()}


def _analyze_sender(sender: str, is_banking_related: bool) -> list[dict[str, str]]:
    warnings: list[dict[str, str]] = []
    if not sender:
        return [
            {
                "impact": "Low",
                "reason": "No sender address provided; sender reputation and domain alignment could not be checked.",
            }
        ]

    email_part = sender.strip()
    display_name = ""
    match = DISPLAY_NAME_EMAIL_RE.fullmatch(email_part)
    if match:
        display_name = match.group(1).strip().strip('"').strip("'")
        email_part = match.group(2).strip()

    domain = email_part.rsplit("@", 1)[-1].lower() if "@" in email_part else ""

    if is_banking_related and FREE_EMAIL_RE.search(email_part):
        warnings.append(
            {
                "impact": "High",
                "reason": f"Sender uses a free email provider ({domain}) for banking/transaction content.",
            }
        )

    if SUSPICIOUS_SENDER_TLD_RE.search(domain):
        warnings.append(
            {
                "impact": "High",
                "reason": f"Sender domain ({domain}) uses a top-level domain frequently abused in phishing.",
            }
        )

    if "xn--" in domain:
        warnings.append(
            {
                "impact": "High",
                "reason": f"Sender domain ({domain}) contains punycode encoding ('xn--').",
            }
        )

    if display_name and SENDER_BANK_RE.search(display_name) and domain:
        if FREE_EMAIL_RE.search(email_part) or (
            domain.count("-") >= 2 and any(k in domain for k in ("verify", "secure", "alert", "kyc", "unlock"))
        ):
            warnings.append(
                {
                    "impact": "High",
                    "reason": f"Display name '{display_name}' implies banking authority but domain is '{domain}'.",
                }
            )

    if domain.count("-") >= 2 and any(k in domain for k in ("verify", "secure", "kyc", "unlock", "help", "refund", "notice")):
        warnings.append(
            {
                "impact": "Medium",
                "reason": f"Sender domain ({domain}) contains multiple hyphens combined with security/action words.",
            }
        )

    return warnings


def _compute_security_risk_score(
    ctx,
    url_report: dict,
    sender_warnings: list[dict[str, str]],
) -> tuple[int, list[dict[str, str]], list[str]]:
    """Compute independent security heuristic risk score (0..100) and explanations."""
    score = 0
    explanations: list[dict[str, str]] = []
    indicators: list[str] = []

    if ctx.coercive_credential_hits:
        score += min(44, 34 + 5 * (len(ctx.coercive_credential_hits) - 1))
        sample = ", ".join(f"'{h}'" for h in ctx.coercive_credential_hits[:3])
        explanations.append(
            {
                "feature": "Coercive credential/KYC request",
                "impact": "High",
                "source": "security_heuristic",
                "reason": f"Requests sensitive credentials or urgent KYC submission ({sample}).",
            }
        )
        indicators.append("Coercive credential or KYC request detected")
    elif ctx.has_safety_advisory:
        explanations.append(
            {
                "feature": "Anti-phishing safety advisory",
                "impact": "Low",
                "source": "security_heuristic",
                "reason": "Mentions OTP/PIN only inside a protective warning ('never share' / 'we never ask').",
            }
        )

    # URL structural evidence
    highest_url = url_report["highest_url_risk"]
    if highest_url == "High":
        score += 34
        first_ev = next(f["evidence"][0] for f in url_report["findings"] if f["risk_level"] == "High")
        explanations.append(
            {
                "feature": "High-risk URL structure",
                "impact": "High",
                "source": "security_heuristic",
                "reason": f"URL exhibits structural phishing indicators: {first_ev}.",
            }
        )
        indicators.append("Suspicious URL structure detected")
    elif highest_url == "Medium":
        score += 22
        first_ev = next(f["evidence"][0] for f in url_report["findings"] if f["risk_level"] == "Medium")
        explanations.append(
            {
                "feature": "Obfuscated or risky URL",
                "impact": "Medium",
                "source": "security_heuristic",
                "reason": f"URL shows cautionary structural signal: {first_ev}.",
            }
        )
        indicators.append("Suspicious URL structure detected")
    elif highest_url == "Low" and url_report["suspicious_url_count"] > 0:
        score += 10
        explanations.append(
            {
                "feature": "Unencrypted HTTP link",
                "impact": "Low",
                "source": "security_heuristic",
                "reason": "Contains an HTTP (non-HTTPS) link without stronger impersonation evidence.",
            }
        )
        indicators.append("Unencrypted HTTP link detected")

    # Sender heuristic checks
    high_sender = [w for w in sender_warnings if w["impact"] == "High"]
    med_sender = [w for w in sender_warnings if w["impact"] == "Medium"]
    if high_sender:
        score += 24
        explanations.append(
            {
                "feature": "Suspicious sender pattern",
                "impact": "High",
                "source": "security_heuristic",
                "reason": high_sender[0]["reason"],
            }
        )
        indicators.append("Suspicious sender pattern detected")
    elif med_sender:
        score += 12
        explanations.append(
            {
                "feature": "Sender domain warning",
                "impact": "Medium",
                "source": "security_heuristic",
                "reason": med_sender[0]["reason"],
            }
        )
        indicators.append("Sender domain warning detected")

    if ctx.threat_urgency_hits:
        score += min(24, 14 + 4 * (len(ctx.threat_urgency_hits) - 1))
        sample = ", ".join(f"'{h}'" for h in ctx.threat_urgency_hits[:3])
        explanations.append(
            {
                "feature": "Urgent or threat wording",
                "impact": "High" if len(ctx.threat_urgency_hits) >= 2 else "Medium",
                "source": "security_heuristic",
                "reason": f"Urgent pressure or account-threat wording detected ({sample}).",
            }
        )
        indicators.append("Urgent or threatening language detected")

    if ctx.lure_hits:
        score += min(18, 12 + 3 * (len(ctx.lure_hits) - 1))
        sample = ", ".join(f"'{h}'" for h in ctx.lure_hits[:3])
        explanations.append(
            {
                "feature": "Action lure phrasing",
                "impact": "Medium",
                "source": "security_heuristic",
                "reason": f"Encourages immediate clicking or fund-release action ({sample}).",
            }
        )
        indicators.append("Suspicious call-to-action wording detected")

    if ctx.has_generic_greeting and (score > 0 or ctx.primary_context == "account_verification"):
        score += 6
        explanations.append(
            {
                "feature": "Generic greeting",
                "impact": "Low",
                "source": "security_heuristic",
                "reason": "Uses an impersonal greeting often seen in mass phishing emails.",
            }
        )
        indicators.append("Generic greeting detected")

    # Neutral transaction context does NOT add phishing risk; structured details
    # provide mild positive context ONLY when no coercive/high-risk signals exist.
    benign_evidence = sum(
        [
            ctx.has_masked_account,
            ctx.has_txn_reference,
            ctx.has_currency_amount,
            ctx.has_balance_mention,
            ctx.has_direct_channel_guidance,
            ctx.has_safety_advisory,
        ]
    )
    if (
        ctx.is_banking_related
        and score == 0
        and url_report["suspicious_url_count"] == 0
        and benign_evidence >= 2
    ):
        explanations.append(
            {
                "feature": f"Routine {ctx.primary_context.replace('_', ' ')} context",
                "impact": "Low",
                "source": "security_heuristic",
                "reason": (
                    f"Contains {benign_evidence} routine transaction-alert signals "
                    "(e.g., masked account, reference ID, amount, balance, or direct-login guidance) "
                    "with zero phishing URLs, threats, or credential requests."
                ),
            }
        )

    return max(0, min(100, score)), explanations, list(dict.fromkeys(indicators))


def _impact_from_ratio(ratio: float) -> str:
    if ratio >= 0.60:
        return "High"
    if ratio >= 0.30:
        return "Medium"
    return "Low"


def _score_model(artifact: dict[str, Any], combined_text: str) -> tuple[float, list[dict], list[dict]]:
    """Run model inference and separate positive (FAKE) & negative (GENUINE) term contributions."""
    w_vocab: dict[str, int] = artifact["vocabulary"]
    w_idf: np.ndarray = artifact["idf"]
    coef: np.ndarray = artifact["coef"]
    intercept: float = float(artifact["intercept"])
    temperature: float = float(artifact.get("temperature", 1.0)) or 1.0
    stop_words: frozenset[str] = frozenset(artifact["stop_words"])
    n_word = int(artifact.get("n_word_features", len(w_vocab)))
    use_char = artifact.get("features") == "word_char"

    word_vec = _vectorize_block(_tokenize_word_ngrams(combined_text, stop_words), w_vocab, w_idf)
    inv_word = {idx: term for term, idx in w_vocab.items()}

    logit = intercept + sum(val * float(coef[idx]) for idx, val in word_vec.items())
    if use_char:
        c_vocab: dict[str, int] = artifact["char_vocabulary"]
        c_idf: np.ndarray = artifact["char_idf"]
        char_vec = _vectorize_block(_char_wb_ngrams(combined_text), c_vocab, c_idf)
        logit += sum(val * float(coef[n_word + idx]) for idx, val in char_vec.items())

    fake_prob = max(0.0, min(1.0, _sigmoid(logit / temperature)))

    # Word-level contributions are human-interpretable (keep char n-grams out of UI prose)
    contributions = [
        (inv_word[idx], val * float(coef[idx]))
        for idx, val in word_vec.items()
        if abs(val * float(coef[idx])) > 1e-6
    ]
    pos_sorted = sorted([c for c in contributions if c[1] > 0], key=lambda x: x[1], reverse=True)[:5]
    neg_sorted = sorted([c for c in contributions if c[1] < 0], key=lambda x: x[1])[:5]

    max_abs = max((abs(w) for _, w in (pos_sorted + neg_sorted)), default=1.0) or 1.0

    pos_list = [
        {
            "feature": term,
            "contribution": round(weight, 4),
            "direction": "FAKE",
            "impact": _impact_from_ratio(abs(weight) / max_abs),
            "reason": f"Word/phrase '{term}' pushed the ML model toward FAKE ({weight:+.3f}).",
        }
        for term, weight in pos_sorted
    ]
    neg_list = [
        {
            "feature": term,
            "contribution": round(weight, 4),
            "direction": "GENUINE",
            "impact": _impact_from_ratio(abs(weight) / max_abs),
            "reason": f"Word/phrase '{term}' pushed the ML model toward GENUINE ({weight:+.3f}).",
        }
        for term, weight in neg_sorted
    ]
    return fake_prob, pos_list, neg_list


def predict_email_v2(
    payload: dict[str, Any],
    model_path: Path = V2_MODEL_PATH,
) -> dict[str, Any]:
    """Run explainable, reliability-aware email classification."""
    subject = str(payload.get("subject") or "").strip()
    body = str(payload.get("body") or "").strip()
    sender = str(payload.get("sender") or "").strip()
    if not subject and not body:
        raise ValueError("At least 'subject' or 'body' must be provided.")

    combined_text = "\n".join(p for p in (subject, body, sender) if p)
    artifact = load_artifact(str(model_path))

    # 1. Pure ML model inference + local feature attributions
    fake_prob, pos_contrib, neg_contrib = _score_model(artifact, combined_text)
    raw_model_pred = "FAKE" if fake_prob >= 0.5 else "GENUINE"
    model_confidence = round(fake_prob if raw_model_pred == "FAKE" else (1.0 - fake_prob), 4)
    model_prediction = raw_model_pred if model_confidence >= UNCERTAIN_CONF_LOW else "UNCERTAIN"

    # 2. Independent transaction context, URL, and sender heuristic analyses
    ctx = analyze_transaction_context(subject, body)
    url_report = analyze_urls(combined_text)
    sender_warnings = _analyze_sender(sender, ctx.is_banking_related)
    security_risk_score, heuristic_explanations, indicators = _compute_security_risk_score(
        ctx, url_report, sender_warnings
    )

    # 3. Reliability-aware final assessment (distinct from raw model prediction!)
    uncertainty_reasons: list[str] = []
    neutral_banking_context = (
        ctx.is_banking_related
        and ctx.primary_context in {"debit", "credit", "payment_confirmation", "statement_notification"}
        and security_risk_score < 20
        and url_report["suspicious_url_count"] == 0
        and not ctx.coercive_credential_hits
        and not ctx.threat_urgency_hits
    )

    if security_risk_score >= 50:
        final_assessment = "FAKE"
    elif raw_model_pred == "FAKE" and security_risk_score >= 25:
        final_assessment = "FAKE"
    elif raw_model_pred == "FAKE" and neutral_banking_context:
        # Honest uncertainty instead of forcing a false positive OR silently whitelisting a bank!
        final_assessment = "UNCERTAIN"
        uncertainty_reasons.append(
            "Domain-shift conflict: the general phishing ML model flagged this email as FAKE, "
            "but independent heuristics found routine banking transaction wording with zero "
            "suspicious URLs, threats, sender spoofing, or credential requests."
        )
        indicators.append("Manual verification recommended (ML vs. transaction context conflict)")
    elif model_confidence < UNCERTAIN_CONF_LOW:
        final_assessment = "UNCERTAIN"
        uncertainty_reasons.append(
            f"Model confidence ({model_confidence:.2f}) is below the reliability threshold ({UNCERTAIN_CONF_LOW:.2f})."
        )
    elif raw_model_pred == "GENUINE" and security_risk_score >= 25:
        final_assessment = "UNCERTAIN"
        uncertainty_reasons.append(
            f"Model predicted GENUINE ({model_confidence:.2f}), but independent security heuristics "
            f"raised a moderate risk score ({security_risk_score}/100)."
        )
    else:
        final_assessment = raw_model_pred

    # Build backward-compatible merged explanations with explicit 'source' tags
    merged_explanations: list[dict[str, str]] = list(heuristic_explanations)
    for item in (pos_contrib[:3] if raw_model_pred == "FAKE" else neg_contrib[:3]):
        merged_explanations.append(
            {
                "feature": f"ML term '{item['feature']}'",
                "impact": item["impact"],
                "source": "ml_model",
                "reason": item["reason"],
            }
        )

    if not indicators and final_assessment == "GENUINE":
        indicators.append("No phishing indicators detected")

    return {
        "model_version": artifact.get("model_version", "v2"),
        "model_prediction": model_prediction,
        "model_confidence": model_confidence,
        "model_fake_probability": round(fake_prob, 4),
        "security_risk_score": security_risk_score,
        "final_assessment": final_assessment,
        "uncertainty_reasons": uncertainty_reasons,
        "model_explanations": {
            "positive_fake_contributions": pos_contrib,
            "negative_genuine_contributions": neg_contrib,
        },
        "heuristic_explanations": heuristic_explanations,
        "explanations": merged_explanations,
        "indicators": list(dict.fromkeys(indicators)),
        "transaction_context": ctx.to_dict(),
        "url_analysis": url_report,
        "sender_warnings": sender_warnings,
    }


if __name__ == "__main__":
    samples = [
        {
            "label": "Legitimate debit notification",
            "subject": "Your account has been debited",
            "body": (
                "INR 1,250.00 has been debited from your A/c XXXX4821 on 23-Dec-2026 "
                "towards Grocery Mart. Ref No: TXN987654321. Available balance is INR 14,320.50."
            ),
            "sender": "alerts@hdfcbank.com",
        },
        {
            "label": "Fake account suspension",
            "subject": "FINAL NOTICE: Your Bank Account Has Been Suspended",
            "body": (
                "Your online banking account has been temporarily suspended due to suspicious activity. "
                "Restore access immediately by verifying your credentials at http://secure-axis-unlock.xyz/login. "
                "Failure to act within 24 hours leads to permanent closure."
            ),
            "sender": "Axis Security <axis-unlock@hotmail.com>",
        },
        {
            "label": "Suspicious URL test (raw IP + CVV)",
            "subject": "Unusual Card Charge Detected Now",
            "body": (
                "Your debit card was charged Rs. 28,500. To block this debit right away, "
                "log in at http://192.0.2.55/card-verify and enter your CVV."
            ),
            "sender": "no-reply@card-alert-desk.click",
        },
        {
            "label": "Ordinary corporate email",
            "subject": "Monthly team meeting schedule",
            "body": (
                "Hi team, attached is the agenda for Thursday's project review at 10:30 AM "
                "in Conference Room B. Please share your status slides before Wednesday evening."
            ),
            "sender": "manager@company.com",
        },
    ]
    for sample in samples:
        print(f"=== {sample['label']} ===")
        print(json.dumps(predict_email_v2(sample), indent=2))
