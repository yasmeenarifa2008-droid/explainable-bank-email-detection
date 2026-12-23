"""Lightweight offline URL structure analyzer for phishing indicators.

Performs static string/URL parsing only — zero network requests or DNS lookups.
Reports concrete structural evidence cautiously rather than claiming a URL is
definitely malicious without external threat-intelligence verification.
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]{3,500}", re.IGNORECASE)
IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")

URL_SHORTENERS: frozenset[str] = frozenset(
    {
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "goo.gl",
        "rb.gy",
        "shorturl.at",
        "is.gd",
        "cutt.ly",
        "ow.ly",
        "buff.ly",
        "tiny.cc",
    }
)

SUSPICIOUS_TLDS: frozenset[str] = frozenset(
    {
        ".xyz",
        ".top",
        ".click",
        ".loan",
        ".work",
        ".zip",
        ".tk",
        ".ml",
        ".ga",
        ".cf",
        ".gq",
        ".info",
        ".buzz",
        ".rest",
        ".support",
        ".cam",
    }
)

# Known bank keywords used ONLY to detect impersonation inside mismatched/hyphenated hosts
BANK_IMPERSONATION_TOKENS: tuple[str, ...] = (
    "hdfc",
    "sbi",
    "icici",
    "axis",
    "kotak",
    "pnb",
    "citi",
    "hsbc",
    "chase",
    "barclays",
    "paypal",
    "bank",
)

# Reference official registered domains for impersonation mismatch comparison
# (NOT a whitelist that automatically clears emails as genuine!)
BANK_BRAND_OFFICIAL_HINTS: dict[str, tuple[str, ...]] = {
    "hdfc": ("hdfcbank.com", "hdfcbank.in"),
    "sbi": ("sbi.co.in", "onlinesbi.sbi", "onlinesbi.com"),
    "icici": ("icicibank.com", "icicibank.in"),
    "axis": ("axisbank.com", "axisbank.co.in"),
    "kotak": ("kotak.com", "kotakbank.com"),
    "paypal": ("paypal.com",),
    "chase": ("chase.com",),
}

ACTION_HOST_TOKENS: tuple[str, ...] = (
    "verify",
    "secure",
    "login",
    "signin",
    "update",
    "kyc",
    "unlock",
    "auth",
    "confirm",
    "cancel",
    "alert",
    "refund",
    "reset",
    "otp",
)


def _is_ip_host(hostname: str) -> bool:
    if not hostname:
        return False
    stripped = hostname.strip("[]")
    try:
        ipaddress.ip_address(stripped)
        return True
    except ValueError:
        return bool(IPV4_RE.fullmatch(stripped))


def _is_official_hint_domain(hostname: str, brand: str) -> bool:
    official_list = BANK_BRAND_OFFICIAL_HINTS.get(brand, ())
    return any(hostname == d or hostname.endswith("." + d) for d in official_list)


def analyze_urls(text: str) -> dict:
    """Inspect URLs in text and return structured, evidence-based risk assessments."""
    raw_urls = URL_RE.findall(text)[:25]
    seen: set[str] = set()
    findings: list[dict] = []
    highest_risk = "None"
    rank = {"None": 0, "Low": 1, "Medium": 2, "High": 3}

    for raw in raw_urls:
        url = raw.rstrip(".,;:!?")
        if url in seen:
            continue
        seen.add(url)

        parsed = urlparse(url)
        scheme = (parsed.scheme or "").lower()
        netloc = (parsed.netloc or "").lower()
        hostname = (parsed.hostname or "").lower()
        path_lower = (parsed.path or "").lower()

        evidence: list[str] = []
        level = "None"

        def bump(new_level: str) -> None:
            nonlocal level
            if rank[new_level] > rank[level]:
                level = new_level

        if "@" in netloc:
            evidence.append("Contains '@' userinfo obfuscation before the true destination host")
            bump("High")

        if _is_ip_host(hostname):
            evidence.append("Uses a raw IP address instead of a registered domain name")
            bump("High")

        if "xn--" in hostname:
            evidence.append("Uses punycode encoding ('xn--'), a common lookalike-domain technique")
            bump("High")

        if hostname in URL_SHORTENERS or any(hostname.endswith("." + s) for s in URL_SHORTENERS):
            evidence.append("Uses a URL shortener that obscures the final destination")
            bump("Medium")

        matched_tld = next((tld for tld in SUSPICIOUS_TLDS if hostname.endswith(tld)), None)
        if matched_tld:
            evidence.append(f"Uses a top-level domain frequently abused in phishing ({matched_tld})")
            bump("Medium")

        # Bank impersonation check based on structural mismatch + action words
        brand_hits = [tok for tok in BANK_IMPERSONATION_TOKENS if tok in hostname]
        action_hits = [tok for tok in ACTION_HOST_TOKENS if tok in hostname or tok in path_lower]
        for brand in brand_hits:
            if brand in BANK_BRAND_OFFICIAL_HINTS and not _is_official_hint_domain(hostname, brand):
                evidence.append(
                    f"Hostname references '{brand}' on a domain that does not match its standard domain"
                )
                bump("High")
                break

        if len(brand_hits) >= 1 and len(action_hits) >= 1 and ("-" in hostname or matched_tld):
            evidence.append(
                "Combines banking and security/action keywords with hyphens or a risky domain structure"
            )
            bump("High")
        elif hostname.count("-") >= 3 or hostname.count(".") >= 4:
            evidence.append("Contains unusually complex subdomain nesting or hyphenation")
            bump("Medium")

        if scheme == "http":
            evidence.append("Uses unencrypted HTTP instead of HTTPS")
            bump("Low")

        if rank[level] > rank[highest_risk]:
            highest_risk = level

        findings.append(
            {
                "url": url,
                "hostname": hostname,
                "risk_level": level if level != "None" else "Low",
                "suspicious": bool(evidence),
                "evidence": evidence or ["No obvious structural URL anomalies detected"],
            }
        )

    suspicious_urls = [f for f in findings if f["suspicious"]]
    return {
        "total_urls": len(findings),
        "suspicious_url_count": len(suspicious_urls),
        "highest_url_risk": highest_risk,
        "findings": findings,
    }
