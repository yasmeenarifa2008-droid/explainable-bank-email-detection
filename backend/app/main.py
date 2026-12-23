"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings, setup_logging
from app.database.connection import init_db
from app.routes import email, health
from app.services.prediction_service import prediction_service

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize logging, SQLite tables, and ML adapter on startup."""
    setup_logging()
    init_db()
    ml_loaded = prediction_service.load_model()
    if ml_loaded:
        logger.info(
            "Startup complete. Active prediction source: %s (%s)",
            prediction_service.active_source,
            prediction_service.active_version,
        )
    else:
        logger.warning(
            "Startup complete. No trained ML model loaded; active prediction source: %s (%s)",
            prediction_service.active_source,
            prediction_service.active_version,
        )
    yield


app = FastAPI(
    title=settings.PROJECT_NAME,
    description=(
        "Backend API for explainable detection of fake bank transaction emails. "
        "Note: When no trained ML artifact is loaded, predictions transparently "
        "identify themselves as 'rule_based_demo'."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred."},
    )


app.include_router(health.router)
app.include_router(email.router, prefix=settings.API_V1_PREFIX)
