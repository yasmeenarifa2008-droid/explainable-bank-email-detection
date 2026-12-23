"""Pydantic request and response schemas for the email detection API."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import settings

EMAIL_ADDR_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DISPLAY_EMAIL_RE = re.compile(r"^[^<>]{1,120}<\s*([^<>\s]+)\s*>$")
AssessmentLabel = Literal["GENUINE", "FAKE", "UNCERTAIN"]


def extract_email_address(sender: str) -> Optional[str]:
    """Return the normalized email address from plain or display-name sender format."""
    cleaned = sender.strip()
    if not cleaned:
        return None
    if EMAIL_ADDR_RE.fullmatch(cleaned):
        return cleaned.lower()
    match = DISPLAY_EMAIL_RE.fullmatch(cleaned)
    if match:
        candidate = match.group(1).strip()
        if EMAIL_ADDR_RE.fullmatch(candidate):
            return candidate.lower()
    return None


class HealthResponse(BaseModel):
    """Response schema for GET /health."""

    status: str = Field(..., examples=["healthy"])
    project: str = Field(..., examples=["Explainable Bank Email Detection"])


class EmailAnalyzeRequest(BaseModel):
    """Input payload for POST /api/v1/analyze."""

    subject: str = Field(
        ...,
        min_length=1,
        max_length=settings.MAX_SUBJECT_LENGTH,
        description="Email subject line.",
        examples=["Your account has been debited"],
    )
    body: str = Field(
        ...,
        min_length=1,
        max_length=settings.MAX_BODY_LENGTH,
        description="Plain-text email body (treated as untrusted input).",
        examples=["Your transaction was successful for INR 2,500 at ABC Store."],
    )
    sender: Optional[str] = Field(
        default=None,
        max_length=320,
        description="Optional sender email address or 'Display Name <email@domain.com>'.",
        examples=["alerts@example.com"],
    )

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, value: str) -> str:
        if "\x00" in value or "\r" in value or "\n" in value:
            raise ValueError("Subject must be a single line without control characters.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subject cannot be empty or whitespace only.")
        return cleaned

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Body contains invalid null byte characters.")
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Body cannot be empty or whitespace only.")
        return cleaned

    @field_validator("sender")
    @classmethod
    def validate_sender(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if "\x00" in value or "\r" in value or "\n" in value:
            raise ValueError("Sender must not contain newlines or control characters.")
        cleaned = value.strip()
        if not cleaned:
            return None
        if extract_email_address(cleaned) is None:
            raise ValueError(
                "Sender must be a valid email address (e.g. alerts@example.com) "
                "or 'Display Name <alerts@example.com>'."
            )
        return cleaned


class ExplanationItem(BaseModel):
    """Single human-readable explanation entry."""

    feature: str = Field(..., examples=["Urgent language"])
    impact: Literal["High", "Medium", "Low"] = Field(..., examples=["High"])
    reason: str = Field(..., examples=["Urgent account verification language detected"])
    source: Optional[str] = Field(default=None, examples=["ml_model"])


class EmailAnalyzeResponse(BaseModel):
    """Response schema for POST /api/v1/analyze.

    Preserves the core contract fields: prediction, confidence, risk_score,
    explanations, indicators, and adds separated explainability, banking context,
    URL inspection, safety recommendations, and uncertainty handling.
    """

    prediction: AssessmentLabel
    confidence: float = Field(..., ge=0.0, le=1.0)
    risk_score: int = Field(..., ge=0, le=100)
    explanations: list[ExplanationItem]
    indicators: list[str]

    prediction_source: Literal["ml_model", "rule_based_demo"]
    model_version: str
    is_demo_fallback: bool
    suspicious_phrases: list[str] = Field(default_factory=list)
    suspicious_urls: list[str] = Field(default_factory=list)
    sender_warnings: list[str] = Field(default_factory=list)

    # Distinct ML vs. security-heuristic fields for reliability and transparency
    model_prediction: Optional[AssessmentLabel] = None
    model_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    model_fake_probability: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    security_risk_score: Optional[int] = Field(default=None, ge=0, le=100)
    final_assessment: Optional[AssessmentLabel] = None
    uncertainty_reasons: list[str] = Field(default_factory=list)
    model_explanations: dict[str, Any] = Field(default_factory=dict)
    heuristic_explanations: list[ExplanationItem] = Field(default_factory=list)
    transaction_context: dict[str, Any] = Field(default_factory=dict)
    url_analysis: dict[str, Any] = Field(default_factory=dict)
    safety_recommendations: list[str] = Field(default_factory=list)

    id: Optional[int] = None
    analyzed_at: str


class HistoryItem(BaseModel):
    """History item returned by GET /api/v1/history."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    subject: str
    body_preview: str
    sender: Optional[str] = None
    prediction: AssessmentLabel
    confidence: float = Field(..., ge=0.0, le=1.0)
    risk_score: int = Field(..., ge=0, le=100)
    prediction_source: str
    model_version: str
    explanations: list[ExplanationItem]
    indicators: list[str]
    suspicious_phrases: list[str]
    suspicious_urls: list[str]
    sender_warnings: list[str]

    model_prediction: Optional[AssessmentLabel] = None
    model_confidence: Optional[float] = None
    model_fake_probability: Optional[float] = None
    security_risk_score: Optional[int] = None
    final_assessment: Optional[AssessmentLabel] = None
    uncertainty_reasons: list[str] = Field(default_factory=list)
    model_explanations: dict[str, Any] = Field(default_factory=dict)
    heuristic_explanations: list[ExplanationItem] = Field(default_factory=list)
    transaction_context: dict[str, Any] = Field(default_factory=dict)
    url_analysis: dict[str, Any] = Field(default_factory=dict)
    safety_recommendations: list[str] = Field(default_factory=list)

    created_at: str
