"""Human-readable explanation builder for rule-based and ML predictions."""

from __future__ import annotations

from typing import Literal

from app.schemas.email_schema import ExplanationItem
from app.services.email_analyzer import EmailAnalysisSignals

IMPACT_ORDER = {"High": 0, "Medium": 1, "Low": 2}


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _sort_explanations(items: list[ExplanationItem]) -> list[ExplanationItem]:
    return sorted(items, key=lambda item: IMPACT_ORDER.get(item.impact, 3))


def build_rule_explanations(
    signals: EmailAnalysisSignals,
    prediction: Literal["GENUINE", "FAKE"],
) -> tuple[list[ExplanationItem], list[str]]:
    """Generate structured explanations and indicator labels from static signals."""
    explanations: list[ExplanationItem] = []
    indicators: list[str] = []

    if signals.sensitive_data_phrases:
        sample = ", ".join(f"'{p}'" for p in signals.sensitive_data_phrases[:3])
        explanations.append(
            ExplanationItem(
                feature="Sensitive credential request",
                impact="High",
                reason=f"Email asks for sensitive banking/KYC information ({sample}).",
            )
        )
        indicators.append("Sensitive credential or KYC request detected")

    if signals.high_risk_url_count > 0:
        explanations.append(
            ExplanationItem(
                feature="Suspicious link",
                impact="High",
                reason="One or more high-risk phishing URLs (IP host, lookalike, or obfuscated link) were found.",
            )
        )
        indicators.append("Suspicious link detected")
    elif signals.medium_risk_url_count > 0:
        explanations.append(
            ExplanationItem(
                feature="Shortened or risky link",
                impact="Medium",
                reason="Email contains a URL shortener or high-risk domain that masks its true destination.",
            )
        )
        indicators.append("Suspicious link detected")
    elif signals.low_risk_url_count > 0:
        explanations.append(
            ExplanationItem(
                feature="Unencrypted link",
                impact="Low",
                reason="Email includes an HTTP (non-HTTPS) link.",
            )
        )
        indicators.append("Unencrypted HTTP link detected")

    if signals.high_risk_sender_warning:
        explanations.append(
            ExplanationItem(
                feature="Suspicious sender",
                impact="High",
                reason=signals.sender_warnings[0],
            )
        )
        indicators.append("Suspicious sender domain detected")
    elif signals.sender_provided and signals.sender_warnings:
        explanations.append(
            ExplanationItem(
                feature="Sender warning",
                impact="Medium",
                reason=signals.sender_warnings[0],
            )
        )
        indicators.append("Sender warning indicator detected")

    if signals.threat_phrases:
        sample = ", ".join(f"'{p}'" for p in signals.threat_phrases[:3])
        explanations.append(
            ExplanationItem(
                feature="Account threat language",
                impact="High",
                reason=f"Threatening account suspension or lockout wording detected ({sample}).",
            )
        )
        indicators.append("Threatening account wording detected")

    if signals.urgency_phrases:
        sample = ", ".join(f"'{p}'" for p in signals.urgency_phrases[:3])
        impact: Literal["High", "Medium"] = (
            "High" if (signals.threat_phrases or signals.sensitive_data_phrases) else "Medium"
        )
        explanations.append(
            ExplanationItem(
                feature="Urgent language",
                impact=impact,
                reason=f"Urgent action phrasing detected ({sample}).",
            )
        )
        indicators.append("Urgent language detected")

    if signals.lure_phrases:
        sample = ", ".join(f"'{p}'" for p in signals.lure_phrases[:3])
        explanations.append(
            ExplanationItem(
                feature="Action lure wording",
                impact="Medium",
                reason=f"Prompt encourages clicking or claiming an action ({sample}).",
            )
        )
        indicators.append("Suspicious call-to-action phrase detected")

    if signals.generic_greetings:
        sample = ", ".join(f"'{p}'" for p in signals.generic_greetings[:2])
        explanations.append(
            ExplanationItem(
                feature="Generic greeting",
                impact="Low",
                reason=f"Uses impersonal greeting commonly seen in bulk phishing emails ({sample}).",
            )
        )
        indicators.append("Generic greeting detected")

    if signals.excessive_punctuation_or_caps:
        explanations.append(
            ExplanationItem(
                feature="Aggressive formatting",
                impact="Low",
                reason="Subject or body uses excessive uppercase text or exclamation marks.",
            )
        )
        indicators.append("Aggressive punctuation or capitalization detected")

    if not signals.sender_provided:
        indicators.append("Sender address not provided")

    if prediction == "GENUINE":
        positive_notes: list[str] = []
        if signals.has_masked_account:
            positive_notes.append("masked account/card number")
        if signals.has_txn_reference:
            positive_notes.append("transaction reference ID")
        if signals.has_amount:
            positive_notes.append("currency amount")

        if positive_notes:
            explanations.append(
                ExplanationItem(
                    feature="Legitimate transaction structure",
                    impact="Low",
                    reason=f"Contains standard alert details ({', '.join(positive_notes)}) without phishing cues.",
                )
            )

        if not explanations:
            explanations.append(
                ExplanationItem(
                    feature="Low phishing signal count",
                    impact="Low",
                    reason="No suspicious links, credential requests, or coercive wording were detected.",
                )
            )

        if not indicators:
            indicators.append("No major phishing indicators detected")

    return _sort_explanations(explanations), _dedupe(indicators)


def build_ml_explanations(
    signals: EmailAnalysisSignals,
    prediction: Literal["GENUINE", "FAKE"],
    ml_attributions: list[tuple[str, float]],
) -> tuple[list[ExplanationItem], list[str]]:
    """Combine ML/SHAP feature attributions with deterministic email indicators."""
    explanations, indicators = build_rule_explanations(signals, prediction)

    if ml_attributions:
        max_abs = max(abs(weight) for _, weight in ml_attributions) or 1.0
        for token, weight in ml_attributions[:5]:
            ratio = abs(weight) / max_abs
            impact: Literal["High", "Medium", "Low"] = (
                "High" if ratio >= 0.65 else ("Medium" if ratio >= 0.3 else "Low")
            )
            direction = "FAKE" if weight > 0 else "GENUINE"
            explanations.append(
                ExplanationItem(
                    feature=f"ML term '{token}'",
                    impact=impact,
                    reason=f"Model feature '{token}' pushed the prediction toward {direction} (weight {weight:+.3f}).",
                )
            )

    return _sort_explanations(explanations)[:10], _dedupe(indicators)
