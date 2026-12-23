"""Actionable user safety recommendations tailored to assessment and detected risks.

Note: Does not claim SPF/DKIM/DMARC checks or live URL threat-intelligence verification.
"""

from __future__ import annotations

from typing import Any


def build_safety_recommendations(
    final_assessment: str,
    transaction_context: dict[str, Any] | None = None,
    url_analysis: dict[str, Any] | None = None,
    sender_warnings: list[str] | None = None,
) -> list[str]:
    """Return concise, practical safety guidance based on the analysis output."""
    ctx = transaction_context or {}
    urls = url_analysis or {}
    risk_wording = ctx.get("risk_wording") or {}
    coercive = risk_wording.get("coercive_credential_hits") or []
    threats = risk_wording.get("threat_urgency_hits") or []
    suspicious_url_count = int(urls.get("suspicious_url_count") or 0)
    has_sender_warning = bool(sender_warnings)

    recommendations: list[str] = []

    if final_assessment == "FAKE":
        recommendations.append(
            "Do not click any links, download attachments, or reply to this email."
        )
        recommendations.append(
            "Never share OTPs, UPI/ATM PINs, CVVs, or netbanking passwords through email links or forms."
        )
        recommendations.append(
            "Verify the alleged transaction independently using your official bank app, saved bookmarks, or the phone number on the back of your card."
        )
        if coercive:
            recommendations.append(
                "If you already entered credentials or an OTP, immediately change your banking password and contact your bank's fraud helpline."
            )
        if suspicious_url_count > 0:
            recommendations.append(
                "Flagged URLs were assessed by static structure only (no live reputation lookup). Treat them as unsafe until verified outside this email."
            )
        if has_sender_warning:
            recommendations.append(
                "Be cautious of sender spoofing: check the full sender address and domain carefully before trusting banking notices."
            )
    elif final_assessment == "UNCERTAIN":
        recommendations.append(
            "Manual verification is required: do not rely solely on this email to take financial action."
        )
        recommendations.append(
            "Confirm whether the transaction appears inside your official mobile banking app or statement."
        )
        recommendations.append(
            "Never share OTPs, PINs, CVVs, or passwords, even if an email appears routine or urgent."
        )
        if threats:
            recommendations.append(
                "Pause before acting on urgent wording—contact your bank through an independently verified channel."
            )
    else:
        recommendations.append(
            "No major phishing signals were flagged, but always double-check unexpected amounts directly in your official bank app."
        )
        recommendations.append(
            "Legitimate banks never ask you to send OTPs, PINs, CVVs, or passwords by email."
        )

    recommendations.append(
        "Note: Email authentication checks (SPF/DKIM/DMARC) and live URL reputation lookups are not performed by this prototype."
    )
    return list(dict.fromkeys(recommendations))
