"""Email analysis and history endpoints."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.connection import get_db
from app.database.models import EmailAnalysis
from app.schemas.email_schema import (
    EmailAnalyzeRequest,
    EmailAnalyzeResponse,
    ExplanationItem,
    HistoryItem,
)
from app.services.prediction_service import prediction_service

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Email Analysis"])


def _safe_json_loads(raw: str) -> list:
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def _to_history_item(record: EmailAnalysis) -> HistoryItem:
    explanations_raw = _safe_json_loads(record.explanations_json)
    explanations = [ExplanationItem(**item) for item in explanations_raw if isinstance(item, dict)]
    created_at = (
        record.created_at.isoformat()
        if record.created_at is not None
        else datetime.now(timezone.utc).isoformat()
    )
    return HistoryItem(
        id=record.id,
        subject=record.subject,
        body_preview=record.body_preview,
        sender=record.sender,
        prediction=record.prediction,  # type: ignore[arg-type]
        confidence=record.confidence,
        risk_score=record.risk_score,
        prediction_source=record.prediction_source,
        model_version=record.model_version,
        explanations=explanations,
        indicators=_safe_json_loads(record.indicators_json),
        suspicious_phrases=_safe_json_loads(record.suspicious_phrases_json),
        suspicious_urls=_safe_json_loads(record.suspicious_urls_json),
        sender_warnings=_safe_json_loads(record.sender_warnings_json),
        created_at=created_at,
    )


@router.post(
    "/analyze",
    response_model=EmailAnalyzeResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze a bank transaction email",
)
def analyze_email(
    payload: EmailAnalyzeRequest,
    db: Session = Depends(get_db),
) -> EmailAnalyzeResponse:
    """Analyze an email's subject, body, and optional sender and persist the result."""
    result = prediction_service.predict(
        subject=payload.subject,
        body=payload.body,
        sender=payload.sender,
    )

    body_preview = payload.body[: settings.BODY_PREVIEW_LENGTH]
    if len(payload.body) > settings.BODY_PREVIEW_LENGTH:
        body_preview = body_preview.rstrip() + "..."

    created_at = datetime.now(timezone.utc)
    record = EmailAnalysis(
        subject=payload.subject,
        body_preview=body_preview,
        sender=payload.sender,
        prediction=result.prediction,
        confidence=result.confidence,
        risk_score=result.risk_score,
        prediction_source=result.prediction_source,
        model_version=result.model_version,
        explanations_json=json.dumps([item.model_dump() for item in result.explanations]),
        indicators_json=json.dumps(result.indicators),
        suspicious_phrases_json=json.dumps(result.suspicious_phrases),
        suspicious_urls_json=json.dumps(result.suspicious_urls),
        sender_warnings_json=json.dumps(result.sender_warnings),
        created_at=created_at,
    )

    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to persist email analysis result: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save analysis history.",
        ) from exc

    logger.info(
        "Analyzed email id=%s prediction=%s risk_score=%s source=%s",
        record.id,
        result.prediction,
        result.risk_score,
        result.prediction_source,
    )

    return EmailAnalyzeResponse(
        prediction=result.prediction,
        confidence=result.confidence,
        risk_score=result.risk_score,
        explanations=result.explanations,
        indicators=result.indicators,
        prediction_source=result.prediction_source,
        model_version=result.model_version,
        is_demo_fallback=result.is_demo_fallback,
        suspicious_phrases=result.suspicious_phrases,
        suspicious_urls=result.suspicious_urls,
        sender_warnings=result.sender_warnings,
        id=record.id,
        analyzed_at=created_at.isoformat(),
    )


@router.get(
    "/history",
    response_model=list[HistoryItem],
    summary="Fetch recent email analysis history",
)
def get_analysis_history(
    limit: int = Query(
        default=settings.HISTORY_DEFAULT_LIMIT,
        ge=1,
        le=settings.HISTORY_MAX_LIMIT,
        description="Maximum number of recent records to return.",
    ),
    db: Session = Depends(get_db),
) -> list[HistoryItem]:
    """Return recent email analyses ordered from newest to oldest."""
    try:
        stmt = (
            select(EmailAnalysis)
            .order_by(EmailAnalysis.created_at.desc(), EmailAnalysis.id.desc())
            .limit(limit)
        )
        records = db.execute(stmt).scalars().all()
    except SQLAlchemyError as exc:
        logger.exception("Failed to fetch analysis history: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve analysis history.",
        ) from exc

    return [_to_history_item(record) for record in records]
