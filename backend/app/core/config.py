"""Configuration and logging setup for the backend service."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")


class Settings:
    """Application settings loaded from environment variables with safe defaults."""

    PROJECT_NAME: str = "Explainable Bank Email Detection"
    API_V1_PREFIX: str = "/api/v1"
    APP_ENV: str = os.getenv("APP_ENV", "development")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()

    def __init__(self) -> None:
        raw_db_url = os.getenv("DATABASE_URL", "").strip()
        if raw_db_url:
            if raw_db_url.startswith("sqlite:///./"):
                rel_name = raw_db_url.replace("sqlite:///./", "", 1)
                self.DATABASE_URL = f"sqlite:///{(BACKEND_DIR / rel_name).as_posix()}"
            else:
                self.DATABASE_URL = raw_db_url
        else:
            self.DATABASE_URL = f"sqlite:///{(BACKEND_DIR / 'bank_emails.db').as_posix()}"

        raw_origins = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
        )
        self.CORS_ORIGINS: list[str] = [
            origin.strip() for origin in raw_origins.split(",") if origin.strip()
        ]

        self.MODEL_PATH: Path = self._resolve_path(
            os.getenv("MODEL_PATH", "ml_artifacts/model.joblib")
        )
        self.VECTORIZER_PATH: Path = self._resolve_path(
            os.getenv("VECTORIZER_PATH", "ml_artifacts/vectorizer.joblib")
        )
        self.MODEL_METADATA_PATH: Path = self._resolve_path(
            os.getenv("MODEL_METADATA_PATH", "ml_artifacts/metadata.json")
        )

        self.MAX_SUBJECT_LENGTH: int = 500
        self.MAX_BODY_LENGTH: int = 20000
        self.BODY_PREVIEW_LENGTH: int = 240
        self.HISTORY_DEFAULT_LIMIT: int = 20
        self.HISTORY_MAX_LIMIT: int = 100

    @staticmethod
    def _resolve_path(value: str) -> Path:
        path = Path(value)
        if path.is_absolute():
            return path
        return BACKEND_DIR / path


settings = Settings()


def setup_logging() -> None:
    """Configure root logging once with a concise timestamped format."""
    level = getattr(logging, settings.LOG_LEVEL, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
