"""Static email signal extraction for phishing and fake bank alert detection.

All submitted email content is treated strictly as untrusted plain text.
No external network requests, DNS lookups, HTML rendering, or dynamic code execution occur here.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.schemas.email_schema import extract_email_address

URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]{3,500}", re.IGNORECASE)
IPV4_HOST_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
BANK_KEYWORD_RE = re.compile(
    r"\b(bank|banking|account|sbi|hdfc|icici|axis|kotak|pnb|bob|canara|citi|"
    r"hsbc|chase|wells\s*fargo|barclays|paypal|upi|neft|imps|rtgs|card|debit|credit|kyc)\b",
    re.IGNORECASE,
)
MASKED_ACCOUNT_RE = re.compile(
    r"(?:a/c|acct|account|card)\s*(?:no\.?|number|#)?\s*(?:ending(?:\s+with|\s+in)?\s*)?"
    r"(?:x{2,}|\*{2,})[\d]{2,6}|(?:ending(?:\s+with|\s+in)\s+\d{4})",
    re.IGNORECASE,
)
TXN_REF_RE = re.compile(
    r"\b(?:utr|rrn|ref(?:erence)?\s*(?:no\.?|id|#)?|txn\s*(?:id|no\.?|ref)?|transaction\s*id)"
    r"\s*[:#\-]?\s*[A-Z0-9]{6,24}\b",
    re.IGNORECASE,
)
AMOUNT_RE = re.compile(
    r"(?:inr|rs\.?|usd|eur|gbp|₹|\$|£|€)\s*[\d,]+(?:\.\d{1,2})?",
    re.IGNORECASE,
)

URGENCY_PHRASES: tuple[str, ...] = (
    "immediately",
    "urgent action required",
    "urgent",
    "within 24 hours",
    "within 12 hours",
    "within 2 hours",
    "act now",
    "verify immediately",
    "verify now",
    "update immediately",
    "respond immediately",
    "final notice",
    "final warning",
    "last chance",
    "expires today",
    "expire today",
    "right away",
    "time sensitive",
)

THREAT_PHRASES: tuple[str, ...] = (
    "account has been suspended",
    "account will be suspended",
    "account suspended",
    "account will be blocked",
    "account blocked",
    "account locked",
    "account will be closed",
    "account terminated",
    "temporarily suspended",
    "temporarily locked",
    "unauthorized login",
    "unauthorized access",
    "suspicious activity detected",
    "avoid suspension",
    "avoid account closure",
    "frozen due to",
    "permanently deactivated",
    "legal action",
)

SENSITIVE_DATA_PHRASES: tuple[str, ...] = (
    "share your otp",
    "enter your otp",
    "send your otp",
    "verify your otp",
    "provide your otp",
    "confirm your pin",
    "enter your pin",
    "atm pin",
    "cvv",
    "card verification value",
    "netbanking password",
    "login password",
    "confirm your password",
    "enter your password",
    "reset your password immediately",
    "verify your kyc",
    "update your kyc",
    "kyc expired",
    "pan card details",
    "aadhaar number",
    "social security number",
    "full card number",
)

LURE_PHRASES: tuple[str, ...] = (
    "click here",
    "click the link below",
    "click below",
    "claim your refund",
    "claim your prize",
    "cashback reward",
    "lottery winner",
    "congratulations you won",
    "unexpected credit",
    "failed kyc",
    "re-activate your account",
    "reactivate your account",
    "confirm your identity",
    "verify your account",
    "validate your account",
)

GENERIC_GREETINGS: tuple[str, ...] = (
    "dear customer",
    "dear valued customer",
    "dear user",
    "dear account holder",
    "dear client",
    "dear sir/madam",
    "dear member",
)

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
        ".buzz",
        ".support",
        ".rest",
        ".monster",
        ".surf",
        ".cam",
    }
)

FREE_EMAIL_PROVIDERS: frozenset[str] = frozenset(
    {
        "gmail.com",
        "yahoo.com",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "protonmail.com",
        "proton.me",
        "icloud.com",
        "yandex.com",
        "rediffmail.com",
        "aol.com",
        "mail.com",
    }
)

SPOOF_HOST_KEYWORDS: tuple[str, ...] = (
    "verify",
    "secure",
    "login",
    "signin",
    "update",
    "kyc",
    "alert",
    "unlock",
    "auth",
    "confirm",
    "wallet",
    "bank",
    "sbi",
    "hdfc",
    "icici",
    "axis",
    "paypal",
    "chase",
)


@dataclass
class EmailAnalysisSignals:
    """Structured evidence extracted from an email's subject, body, and sender."""

    urgency_phrases: list[str] = field(default_factory=list)
    threat_phrases: list[str] = field(default_factory=list)
    sensitive_data_phrases: list[str] = field(default_factory=list)
    lure_phrases: list[str] = field(default_factory=list)
    generic_greetings: list[str] = field(default_factory=list)
    suspicious_phrases: list[str] = field(default_factory=list)

    urls: list[str] = field(default_factory=list)
    suspicious_urls: list[str] = field(default_factory=list)
    high_risk_url_count: int = 0
    medium_risk_url_count: int = 0
    low_risk_url_count: int = 0

    sender_provided: bool = False
    sender_warnings: list[str] = field(default_factory=list)
    high_risk_sender_warning: bool = False

    has_masked_account: bool = False
    has_txn_reference: bool = False
    has_amount: bool = False
    has_bank_context: bool = False
    excessive_punctuation_or_caps: bool = False


def _find_phrases(text_lower: str, phrases: tuple[str, ...]) -> list[str]:
    matches: list[str] = []
    for phrase in phrases:
        pattern = r"\b" + re.escape(phrase) + r"\b"
        if re.search(pattern, text_lower):
            matches.append(phrase)
    return matches


def _is_ip_address(hostname: str) -> bool:
    if not hostname:
        return False
    cleaned = hostname.strip("[]")
    try:
        ipaddress.ip_address(cleaned)
        return True
    except ValueError:
        return bool(IPV4_HOST_RE.fullmatch(cleaned))


def _analyze_urls(text: str) -> tuple[list[str], list[str], int, int, int]:
    raw_urls = URL_RE.findall(text)[:25]
    seen: set[str] = set()
    urls: list[str] = []
    suspicious: list[str] = []
    high_count = 0
    medium_count = 0
    low_count = 0

    for raw in raw_urls:
        url = raw.rstrip(".,;:!?")
        if url in seen:
            continue
        seen.add(url)
        urls.append(url)

        parsed = urlparse(url)
        scheme = (parsed.scheme or "").lower()
        hostname = (parsed.hostname or "").lower()
        netloc = (parsed.netloc or "").lower()
        reasons: list[str] = []
        severity = "none"

        if "@" in netloc:
            reasons.append("uses '@' obfuscation in URL authority")
            severity = "high"

        if _is_ip_address(hostname):
            reasons.append("uses raw IP address instead of a domain")
            severity = "high"

        if "xn--" in hostname:
            reasons.append("uses punycode (possible lookalike domain)")
            severity = "high"

        if hostname in URL_SHORTENERS or any(hostname.endswith("." + s) for s in URL_SHORTENERS):
            reasons.append("uses URL shortener hiding the real destination")
            if severity != "high":
                severity = "medium"

        if any(hostname.endswith(tld) for tld in SUSPICIOUS_TLDS):
            reasons.append("uses high-risk top-level domain")
            if severity != "high":
                severity = "medium"

        keyword_hits = sum(1 for kw in SPOOF_HOST_KEYWORDS if kw in hostname)
        if keyword_hits >= 2 and ("-" in hostname or any(ch.isdigit() for ch in hostname)):
            reasons.append("domain combines bank/security keywords with hyphens or digits")
            severity = "high"
        elif hostname.count("-") >= 3 or hostname.count(".") >= 4:
            reasons.append("unusually complex subdomain or hyphenated hostname")
            if severity != "high":
                severity = "medium"

        if scheme == "http":
            reasons.append("uses unencrypted HTTP link")
            if severity == "none":
                severity = "low"

        if reasons:
            suspicious.append(f"{url} ({', '.join(reasons)})")
            if severity == "high":
                high_count += 1
            elif severity == "medium":
                medium_count += 1
            else:
                low_count += 1

    return urls, suspicious, high_count, medium_count, low_count


def _analyze_sender(sender: str | None, has_bank_context: bool) -> tuple[bool, list[str], bool]:
    if not sender:
        return (
            False,
            ["No sender address provided; sender authenticity could not be verified"],
            False,
        )

    warnings: list[str] = []
    high_risk = False

    email_addr = extract_email_address(sender)
    if not email_addr or "@" not in email_addr:
        return True, ["Sender address format could not be verified"], False

    local_part, domain = email_addr.rsplit("@", 1)
    display_name = ""
    if "<" in sender:
        display_name = sender.split("<", 1)[0].strip().strip('"').strip("'").lower()

    if domain in FREE_EMAIL_PROVIDERS and (has_bank_context or BANK_KEYWORD_RE.search(display_name)):
        warnings.append(
            f"Uses free email provider ({domain}) for a banking/transaction message"
        )
        high_risk = True

    if any(domain.endswith(tld) for tld in SUSPICIOUS_TLDS):
        warnings.append(f"Sender domain ({domain}) uses a high-risk top-level domain")
        high_risk = True

    if "xn--" in domain:
        warnings.append(f"Sender domain ({domain}) uses punycode characters")
        high_risk = True

    if display_name and BANK_KEYWORD_RE.search(display_name):
        domain_base = domain.split(".", 1)[0]
        if domain in FREE_EMAIL_PROVIDERS or (
            len(domain_base) > 3 and domain_base not in re.sub(r"[^a-z0-9]", "", display_name)
        ):
            # Avoid false positive on normal official subdomains like alerts.hdfcbank.com
            if not any(part in re.sub(r"[^a-z0-9]", "", display_name) for part in domain.split(".")[:-1] if len(part) >= 4):
                warnings.append(
                    f"Display name references a bank, but domain is '{domain}'"
                )
                high_risk = True

    if domain.count("-") >= 2 and any(kw in domain for kw in SPOOF_HOST_KEYWORDS):
        warnings.append(f"Sender domain ({domain}) has suspicious hyphenated security keywords")
        high_risk = True

    if any(digit in domain for digit in ("0", "1", "3", "5")) and any(
        kw in domain for kw in ("pay", "bank", "sb1", "hdf", "ic1", "c1t", "login", "kyc")
    ):
        warnings.append(f"Sender domain ({domain}) contains possible lookalike digits")
        high_risk = True

    if local_part in {"no-reply-verify", "urgent-alerts", "kyc-update", "security-alert"}:
        warnings.append(f"Sender mailbox prefix ({local_part}) resembles a common phishing alias")

    return True, warnings, high_risk


def _has_excessive_formatting(subject: str, body: str) -> bool:
    alpha_chars = [ch for ch in subject if ch.isalpha()]
    upper_ratio = (
        sum(1 for ch in alpha_chars if ch.isupper()) / len(alpha_chars)
        if len(alpha_chars) >= 8
        else 0.0
    )
    exclamation_count = (subject + " " + body).count("!")
    return upper_ratio >= 0.7 or exclamation_count >= 4


def analyze_email_signals(subject: str, body: str, sender: str | None = None) -> EmailAnalysisSignals:
    """Extract deterministic phishing and authenticity signals from an email."""
    combined = f"{subject}\n{body}"
    combined_lower = combined.lower()

    urgency = _find_phrases(combined_lower, URGENCY_PHRASES)
    threats = _find_phrases(combined_lower, THREAT_PHRASES)
    sensitive = _find_phrases(combined_lower, SENSITIVE_DATA_PHRASES)
    lures = _find_phrases(combined_lower, LURE_PHRASES)
    greetings = _find_phrases(combined_lower, GENERIC_GREETINGS)

    suspicious_phrases = list(dict.fromkeys(sensitive + threats + urgency + lures + greetings))
    has_bank_context = bool(BANK_KEYWORD_RE.search(combined))

    urls, suspicious_urls, high_urls, med_urls, low_urls = _analyze_urls(combined)
    sender_provided, sender_warnings, high_sender = _analyze_sender(sender, has_bank_context)

    return EmailAnalysisSignals(
        urgency_phrases=urgency,
        threat_phrases=threats,
        sensitive_data_phrases=sensitive,
        lure_phrases=lures,
        generic_greetings=greetings,
        suspicious_phrases=suspicious_phrases,
        urls=urls,
        suspicious_urls=suspicious_urls,
        high_risk_url_count=high_urls,
        medium_risk_url_count=med_urls,
        low_risk_url_count=low_urls,
        sender_provided=sender_provided,
        sender_warnings=sender_warnings,
        high_risk_sender_warning=high_sender,
        has_masked_account=bool(MASKED_ACCOUNT_RE.search(combined)),
        has_txn_reference=bool(TXN_REF_RE.search(combined)),
        has_amount=bool(AMOUNT_RE.search(combined)),
        has_bank_context=has_bank_context,
        excessive_punctuation_or_caps=_has_excessive_formatting(subject, body),
    )
