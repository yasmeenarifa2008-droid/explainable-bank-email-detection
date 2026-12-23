"""Transaction context analyzer for banking notification emails.

Purpose:
Distinguish *neutral* banking notification contexts (debit, credit, payment
confirmation, statement notice) from *coercive phishing* contexts (credential
harvesting, account threats, urgent KYC demands). Banking terms alone are NOT
treated as phishing evidence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Context detection patterns (neutral functional categories)
CONTEXT_PATTERNS: dict[str, tuple[str, ...]] = {
    "debit": (
        r"\b(?:has been |was )?debited\b",
        r"\bdebit\s+(?:alert|transaction|confirmation|notice)\b",
        r"\bpurchase\s+of\b",
        r"\bcharged\s+(?:on|to)\b",
        r"\bsent\s+from\s+(?:your\s+)?(?:a/c|acct|account)\b",
    ),
    "credit": (
        r"\b(?:has been |is |was )?credited\b",
        r"\bcredit\s+alert\b",
        r"\bsalary\s+deposit\b",
        r"\brefund\s+(?:of|credited)\b",
        r"\bamount\s+received\b",
    ),
    "payment_confirmation": (
        r"\bpayment\s+(?:confirmation|receipt|successful|completed)\b",
        r"\bthank\s+you\s+for\s+your\s+payment\b",
        r"\brecurring\s+transfer\b",
        r"\btransfer\s+(?:successful|completed)\b",
        r"\bpaid\s+to\b",
        r"\bstatus:\s*completed\b",
    ),
    "transaction_failure": (
        r"\btransaction\s+(?:failed|declined)\b",
        r"\bpayment\s+(?:failed|declined)\b",
        r"\brefund\s+failed\b",
        r"\bfailed\s+to\s+credit\b",
        r"\btransfer\s+(?:was\s+)?held\b",
        r"\bneft\s+payment\s+failed\b",
    ),
    "statement_notification": (
        r"\be-?statement\b",
        r"\bbank\s+statement\b",
        r"\baccount\s+summary\b",
        r"\bcard\s+statement\b",
        r"\bstatement\s+period\b",
        r"\btotal\s+amount\s+due\b",
        r"\bclosing\s+balance\b",
    ),
    "account_verification": (
        r"\bverify\s+(?:your\s+)?(?:account|identity|credentials|details|kyc)\b",
        r"\bverification\s+(?:required|form)\b",
        r"\bupdate\s+(?:your\s+)?kyc\b",
        r"\bconfirm\s+(?:your\s+)?identity\b",
        r"\bre-?verify\b",
        r"\bvalidate\s+(?:your\s+)?account\b",
        r"\bre-?activate\s+(?:your\s+)?account\b",
    ),
}

# Coercive phishing language (distinguished from legitimate safety advisories!)
SAFETY_ADVISORY_RE = re.compile(
    r"(?:we\s+never\s+ask\s+for|never\s+share\s+your|do\s+not\s+share\s+your)"
    r"[^.\n]{0,80}(?:otp|pin|cvv|password|passcode)",
    re.IGNORECASE,
)

COERCIVE_CREDENTIAL_PATTERNS: tuple[str, ...] = (
    r"\b(?:share|enter|send|submit|provide|confirm|reply\s+with|verify)\s+(?:your\s+)?(?:\d+-digit\s+)?(?:otp|one-time\s+passcode|upi\s+pin|atm\s+pin|pin|cvv|password|netbanking\s+password)\b",
    r"\b(?:confirm|enter|submit|provide)\s+(?:your\s+)?(?:full\s+)?(?:debit\s+|credit\s+)?card\s+number\b",
    r"\b(?:kyc\s+(?:expired|failed|incomplete)|update\s+(?:your\s+)?kyc|pan\s+and\s+aadhaar\s+kyc)\b",
    r"\breset\s+your\s+password\s+immediately\b",
)

THREAT_URGENCY_PATTERNS: tuple[str, ...] = (
    r"\b(?:account|card)\s+(?:has\s+been|is|will\s+be)\s+(?:temporarily\s+)?(?:suspended|blocked|locked|frozen|closed|deactivated)\b",
    r"\b(?:final\s+notice|final\s+warning|permanent\s+closure|avoid\s+legal\s+action)\b",
    r"\b(?:within\s+(?:2|6|12|24)\s+hours|expires\s+today|frozen\s+today|right\s+away)\b",
    r"\bcancel\s+the\s+transaction\s+immediately\b",
    r"\burgent\b",
    r"\bimmediately\b",
)

LURE_PATTERNS: tuple[str, ...] = (
    r"\bclick\s+(?:here|below)\b",
    r"\bclaim\s+(?:your\s+)?(?:refund|prize|reward)\b",
    r"\breverse\s+this\s+charge\b",
    r"\bblock\s+this\s+debit\b",
    r"\bto\s+release\s+your\s+funds\b",
    r"\brestore\s+access\b",
)

# Structured legitimate-alert indicators
MASKED_ACCOUNT_RE = re.compile(
    r"(?:a/c|acct|account|card)\s*(?:no\.?|number|#)?\s*(?:ending(?:\s+with|\s+in)?\s*)?"
    r"(?:x{2,}|\*{2,})?\d{4}\b",
    re.IGNORECASE,
)
TXN_REF_RE = re.compile(
    r"\b(?:utr|rrn|ref(?:erence)?(?:\s+no\.?|\s+id)?|txn(?:\s+id|\s+no\.?)?|"
    r"transaction\s+id|confirmation\s+number|auth\s+code|payment\s+reference)\s*[:#\-]?\s*[A-Z0-9\-]{5,24}\b",
    re.IGNORECASE,
)
AMOUNT_RE = re.compile(
    r"(?:inr|rs\.?|usd|eur|gbp|₹|\$|£|€)\s*[\d,]+(?:\.\d{1,2})?",
    re.IGNORECASE,
)
BALANCE_RE = re.compile(
    r"\b(?:available|updated|current|opening|closing)\s+balance\b",
    re.IGNORECASE,
)
DIRECT_CHANNEL_RE = re.compile(
    r"\b(?:official\s+(?:mobile\s+)?(?:banking\s+)?app|official\s+bank\s+app|"
    r"number\s+on\s+the\s+back\s+of\s+your\s+card|using\s+your\s+own\s+bookmarks|"
    r"visit\s+your\s+branch|no\s+action\s+is\s+needed)\b",
    re.IGNORECASE,
)
GENERIC_GREETING_RE = re.compile(
    r"\b(?:dear\s+customer|dear\s+valued\s+customer|dear\s+user|dear\s+account\s+holder)\b",
    re.IGNORECASE,
)
BANK_CONTEXT_RE = re.compile(
    r"\b(?:bank|banking|account|a/c|upi|neft|imps|rtgs|debit|credit|card|statement|kyc|hdfc|sbi|icici|axis|kotak|citi)\b",
    re.IGNORECASE,
)


@dataclass
class TransactionContextResult:
    contexts: list[str] = field(default_factory=list)
    primary_context: str = "general"
    is_banking_related: bool = False
    has_masked_account: bool = False
    has_txn_reference: bool = False
    has_currency_amount: bool = False
    has_balance_mention: bool = False
    has_direct_channel_guidance: bool = False
    has_safety_advisory: bool = False
    has_generic_greeting: bool = False
    coercive_credential_hits: list[str] = field(default_factory=list)
    threat_urgency_hits: list[str] = field(default_factory=list)
    lure_hits: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "primary_context": self.primary_context,
            "detected_contexts": self.contexts,
            "is_banking_related": self.is_banking_related,
            "structured_evidence": {
                "has_masked_account": self.has_masked_account,
                "has_txn_reference": self.has_txn_reference,
                "has_currency_amount": self.has_currency_amount,
                "has_balance_mention": self.has_balance_mention,
                "has_direct_channel_guidance": self.has_direct_channel_guidance,
                "has_safety_advisory": self.has_safety_advisory,
            },
            "risk_wording": {
                "coercive_credential_hits": self.coercive_credential_hits,
                "threat_urgency_hits": self.threat_urgency_hits,
                "lure_hits": self.lure_hits,
                "has_generic_greeting": self.has_generic_greeting,
            },
        }


def _collect_matches(text: str, patterns: tuple[str, ...]) -> list[str]:
    hits: list[str] = []
    for pattern in patterns:
        for match in re.findall(pattern, text, flags=re.IGNORECASE):
            val = match.strip().lower() if isinstance(match, str) else str(match).strip().lower()
            if val and val not in hits:
                hits.append(val)
    return hits


def analyze_transaction_context(subject: str, body: str) -> TransactionContextResult:
    """Extract functional banking context and separate neutral wording from coercive cues."""
    combined = f"{subject}\n{body}"

    contexts: list[str] = []
    for name, patterns in CONTEXT_PATTERNS.items():
        if any(re.search(pat, combined, flags=re.IGNORECASE) for pat in patterns):
            contexts.append(name)

    primary = contexts[0] if contexts else "general"
    has_safety_advisory = bool(SAFETY_ADVISORY_RE.search(combined))

    # Strip safety advisories before scanning for coercive credential requests
    # so "We never ask for your UPI PIN or OTP" is NOT flagged as credential theft!
    sanitized_for_creds = SAFETY_ADVISORY_RE.sub(" ", combined)
    coercive_hits = _collect_matches(sanitized_for_creds, COERCIVE_CREDENTIAL_PATTERNS)
    threat_hits = _collect_matches(combined, THREAT_URGENCY_PATTERNS)
    lure_hits = _collect_matches(combined, LURE_PATTERNS)

    return TransactionContextResult(
        contexts=contexts,
        primary_context=primary,
        is_banking_related=bool(contexts or BANK_CONTEXT_RE.search(combined)),
        has_masked_account=bool(MASKED_ACCOUNT_RE.search(combined)),
        has_txn_reference=bool(TXN_REF_RE.search(combined)),
        has_currency_amount=bool(AMOUNT_RE.search(combined)),
        has_balance_mention=bool(BALANCE_RE.search(combined)),
        has_direct_channel_guidance=bool(DIRECT_CHANNEL_RE.search(combined)),
        has_safety_advisory=has_safety_advisory,
        has_generic_greeting=bool(GENERIC_GREETING_RE.search(combined)),
        coercive_credential_hits=coercive_hits,
        threat_urgency_hits=threat_hits,
        lure_hits=lure_hits,
    )
