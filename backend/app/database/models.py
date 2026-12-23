"""SQLAlchemy ORM models for storing email analysis history."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.connection import Base


class EmailAnalysis(Base):
    """Persisted record of a single email risk analysis."""

    __tablename__ = "email_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True, autoincrement=True)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    body_preview: Mapped[str] = mapped_column(String(300), nullable=False)
    sender: Mapped[str | None] = mapped_column(String(320), nullable=True)

    prediction: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    prediction_source: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)

    explanations_json: Mapped[str] = mapped_column(Text, nullable=False)
    indicators_json: Mapped[str] = mapped_column(Text, nullable=False)
    suspicious_phrases_json: Mapped[str] = mapped_column(Text, nullable=False)
    suspicious_urls_json: Mapped[str] = mapped_column(Text, nullable=False)
    sender_warnings_json: Mapped[str] = mapped_column(Text, nullable=False)
    extra_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
