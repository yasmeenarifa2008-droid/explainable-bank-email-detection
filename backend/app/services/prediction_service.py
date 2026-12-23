"""Prediction service with clean ML model adapter interface and demo fallback.

Rules:
- Never fabricate ML accuracy or disguise rule-based output as a trained ML model.
- When a trained model artifact is supplied at MODEL_PATH, it is loaded cleanly
  without changing API routes or schemas.
- Until the ML artifact is available, RuleBasedDemoClassifier serves clearly labeled
  demo predictions with prediction_source="rule_based_demo".
"""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from app.core.config import settings
from app.schemas.email_schema import ExplanationItem
from app.services.email_analyzer import EmailAnalysisSignals, analyze_email_signals
from app.services.explanation_service import build_ml_explanations, build_rule_explanations

logger = logging.getLogger(__name__)


@dataclass
class PredictionResult:
    """Unified output returned by any prediction backend."""

    prediction: Literal["GENUINE", "FAKE"]
    confidence: float
    risk_score: int
    prediction_source: Literal["ml_model", "rule_based_demo"]
    model_version: str
    is_demo_fallback: bool
    explanations: list[ExplanationItem]
    indicators: list[str]
    suspicious_phrases: list[str]
    suspicious_urls: list[str]
    sender_warnings: list[str]


class BaseEmailModelAdapter(ABC):
    """Contract for plugging in a trained ML model and explainability pipeline."""

    @property
    @abstractmethod
    def is_loaded(self) -> bool:
        """Return True if the model artifact is ready for inference."""

    @property
    @abstractmethod
    def model_version(self) -> str:
        """Human-readable model identifier."""

    @abstractmethod
    def predict(
        self,
        subject: str,
        body: str,
        sender: str | None,
        signals: EmailAnalysisSignals,
    ) -> PredictionResult:
        """Classify an email and return explanations."""


class JoblibMLModelAdapter(BaseEmailModelAdapter):
    """Adapter for a scikit-learn Pipeline or (model, vectorizer) joblib artifact.

    Supports optional metadata.json containing:
      {
        "model_version": "rf-v1",
        "fake_label": 1,
        "label_mapping": {"0": "GENUINE", "1": "FAKE"}
      }
    """

    def __init__(
        self,
        model_path: Path,
        vectorizer_path: Path,
        metadata_path: Path,
    ) -> None:
        self._model_path = model_path
        self._vectorizer_path = vectorizer_path
        self._metadata_path = metadata_path
        self._model: Any = None
        self._vectorizer: Any = None
        self._version: str = "ml-unloaded"
        self._fake_label: Any = 1
        self._label_mapping: dict[str, str] = {"0": "GENUINE", "1": "FAKE", "fake": "FAKE", "genuine": "GENUINE"}
        self._loaded: bool = False

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def model_version(self) -> str:
        return self._version

    def load(self) -> bool:
        """Attempt to load ML artifacts from disk. Returns False cleanly if unavailable."""
        self._loaded = False
        self._model = None
        self._vectorizer = None

        if not self._model_path.exists():
            logger.info(
                "ML model artifact not found at %s; using clearly labeled rule_based_demo fallback.",
                self._model_path,
            )
            return False

        try:
            import joblib  # Optional dependency; imported lazily.
        except ImportError:
            logger.warning(
                "ML model exists at %s, but 'joblib' is not installed. Falling back to rule_based_demo.",
                self._model_path,
            )
            return False

        try:
            if self._metadata_path.exists():
                metadata = json.loads(self._metadata_path.read_text(encoding="utf-8"))
                self._version = str(metadata.get("model_version", self._model_path.stem))
                if "fake_label" in metadata:
                    self._fake_label = metadata["fake_label"]
                if isinstance(metadata.get("label_mapping"), dict):
                    self._label_mapping = {
                        str(k).lower(): str(v).upper()
                        for k, v in metadata["label_mapping"].items()
                    }
            else:
                self._version = self._model_path.stem

            self._model = joblib.load(self._model_path)

            if self._vectorizer_path.exists():
                self._vectorizer = joblib.load(self._vectorizer_path)

            self._loaded = True
            logger.info("Loaded ML model artifact '%s' from %s", self._version, self._model_path)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to load ML model from %s: %s", self._model_path, exc)
            self._loaded = False
            return False

    def _map_label(self, raw_label: Any) -> Literal["GENUINE", "FAKE"]:
        key = str(raw_label).strip().lower()
        mapped = self._label_mapping.get(key)
        if mapped in ("GENUINE", "FAKE"):
            return mapped  # type: ignore[return-value]
        if key in ("fake", "phishing", "spam", "fraud", "1", "true"):
            return "FAKE"
        return "GENUINE"

    def _extract_attributions(self, text: str) -> list[tuple[str, float]]:
        """Extract top local term attributions via SHAP or linear coefficients when supported."""
        try:
            vectorizer = self._vectorizer
            estimator = self._model

            if vectorizer is None and hasattr(self._model, "named_steps"):
                steps = list(self._model.named_steps.values())
                if len(steps) >= 2:
                    vectorizer = steps[0]
                    estimator = steps[-1]

            if vectorizer is None or not hasattr(vectorizer, "transform") or not hasattr(
                vectorizer, "get_feature_names_out"
            ):
                return []

            vector = vectorizer.transform([text])
            feature_names = vectorizer.get_feature_names_out()

            # Prefer linear coefficient contributions for speed and stability.
            if hasattr(estimator, "coef_"):
                coef = estimator.coef_[0]
                row = vector.tocoo()
                contributions: list[tuple[str, float]] = []
                for idx, val in zip(row.col, row.data):
                    weight = float(val * coef[idx])
                    if abs(weight) > 1e-6:
                        contributions.append((str(feature_names[idx]), weight))
                contributions.sort(key=lambda item: abs(item[1]), reverse=True)
                return contributions[:8]

            # Optional SHAP fallback if installed for tree/general models.
            try:
                import shap  # type: ignore[import-not-found]

                explainer = shap.Explainer(estimator)
                shap_values = explainer(vector.toarray())
                vals = shap_values.values[0]
                if getattr(vals, "ndim", 1) > 1:
                    vals = vals[:, -1]
                nonzero_idx = vector.nonzero()[1]
                contributions = [
                    (str(feature_names[i]), float(vals[i]))
                    for i in nonzero_idx
                    if abs(float(vals[i])) > 1e-6
                ]
                contributions.sort(key=lambda item: abs(item[1]), reverse=True)
                return contributions[:8]
            except Exception:  # noqa: BLE001
                return []
        except Exception as exc:  # noqa: BLE001
            logger.debug("ML attribution extraction skipped: %s", exc)
            return []

    def predict(
        self,
        subject: str,
        body: str,
        sender: str | None,
        signals: EmailAnalysisSignals,
    ) -> PredictionResult:
        if not self._loaded or self._model is None:
            raise RuntimeError("ML model adapter is not loaded.")

        text_parts = [subject, body]
        if sender:
            text_parts.append(sender)
        combined_text = "\n".join(text_parts)

        features = (
            self._vectorizer.transform([combined_text])
            if self._vectorizer is not None
            else [combined_text]
        )

        raw_pred = self._model.predict(features)[0]
        prediction = self._map_label(raw_pred)

        fake_prob: float | None = None
        if hasattr(self._model, "predict_proba"):
            probs = self._model.predict_proba(features)[0]
            classes = list(getattr(self._model, "classes_", []))
            fake_idx = None
            for i, cls in enumerate(classes):
                if cls == self._fake_label or self._map_label(cls) == "FAKE":
                    fake_idx = i
                    break
            if fake_idx is not None:
                fake_prob = float(probs[fake_idx])
            else:
                fake_prob = float(max(probs))

        if fake_prob is not None:
            fake_prob = max(0.0, min(1.0, fake_prob))
            risk_score = int(round(fake_prob * 100))
            confidence = round(fake_prob if prediction == "FAKE" else (1.0 - fake_prob), 4)
        else:
            risk_score = 80 if prediction == "FAKE" else 20
            confidence = 0.8

        attributions = self._extract_attributions(combined_text)
        explanations, indicators = build_ml_explanations(signals, prediction, attributions)

        return PredictionResult(
            prediction=prediction,
            confidence=confidence,
            risk_score=risk_score,
            prediction_source="ml_model",
            model_version=self._version,
            is_demo_fallback=False,
            explanations=explanations,
            indicators=indicators,
            suspicious_phrases=signals.suspicious_phrases,
            suspicious_urls=signals.suspicious_urls,
            sender_warnings=signals.sender_warnings,
        )


class RuleBasedDemoClassifier:
    """Temporary transparent heuristic classifier used until the ML model is supplied."""

    VERSION = "demo-rules-v1"
    SOURCE: Literal["rule_based_demo"] = "rule_based_demo"

    def predict(self, signals: EmailAnalysisSignals) -> PredictionResult:
        score = 0

        if signals.sensitive_data_phrases:
            score += min(45, 35 + 5 * (len(signals.sensitive_data_phrases) - 1))

        if signals.high_risk_url_count > 0:
            score += min(40, 30 + 10 * (signals.high_risk_url_count - 1))
        if signals.medium_risk_url_count > 0:
            score += min(28, 20 + 8 * (signals.medium_risk_url_count - 1))
        if signals.low_risk_url_count > 0:
            score += 12

        if signals.high_risk_sender_warning:
            score += 24
        elif signals.sender_provided and signals.sender_warnings:
            score += 10

        if signals.threat_phrases:
            score += min(28, 20 + 4 * (len(signals.threat_phrases) - 1))

        if signals.urgency_phrases:
            score += min(20, 12 + 4 * (len(signals.urgency_phrases) - 1))

        if signals.lure_phrases:
            score += min(20, 12 + 4 * (len(signals.lure_phrases) - 1))

        if signals.generic_greetings:
            score += 8

        if signals.excessive_punctuation_or_caps:
            score += 6

        # Mild downward adjustment for legitimate transaction structure only when
        # no high-severity phishing signals are present.
        if (
            not signals.sensitive_data_phrases
            and signals.high_risk_url_count == 0
            and not signals.high_risk_sender_warning
        ):
            if signals.has_masked_account:
                score -= 10
            if signals.has_txn_reference:
                score -= 8
            if signals.has_amount and not signals.suspicious_urls:
                score -= 5

        risk_score = max(0, min(100, score))
        prediction: Literal["GENUINE", "FAKE"] = "FAKE" if risk_score >= 50 else "GENUINE"

        # Honest heuristic confidence proportional to distance from decision threshold (50).
        distance = abs(risk_score - 50) / 50.0
        confidence = round(min(0.96, max(0.55, 0.55 + distance * 0.41)), 2)

        explanations, indicators = build_rule_explanations(signals, prediction)

        return PredictionResult(
            prediction=prediction,
            confidence=confidence,
            risk_score=risk_score,
            prediction_source=self.SOURCE,
            model_version=self.VERSION,
            is_demo_fallback=True,
            explanations=explanations,
            indicators=indicators,
            suspicious_phrases=signals.suspicious_phrases,
            suspicious_urls=signals.suspicious_urls,
            sender_warnings=signals.sender_warnings,
        )


class PredictionService:
    """Facade coordinating signal extraction, ML inference, and safe fallback."""

    def __init__(self, ml_adapter: BaseEmailModelAdapter | None = None) -> None:
        self._ml_adapter = ml_adapter or JoblibMLModelAdapter(
            model_path=settings.MODEL_PATH,
            vectorizer_path=settings.VECTORIZER_PATH,
            metadata_path=settings.MODEL_METADATA_PATH,
        )
        self._fallback = RuleBasedDemoClassifier()

    def load_model(self) -> bool:
        """Load the ML adapter if it supports disk loading."""
        if isinstance(self._ml_adapter, JoblibMLModelAdapter):
            return self._ml_adapter.load()
        return self._ml_adapter.is_loaded

    @property
    def active_source(self) -> str:
        return "ml_model" if self._ml_adapter.is_loaded else self._fallback.SOURCE

    @property
    def active_version(self) -> str:
        return self._ml_adapter.model_version if self._ml_adapter.is_loaded else self._fallback.VERSION

    def predict(
        self,
        subject: str,
        body: str,
        sender: str | None = None,
    ) -> PredictionResult:
        signals = analyze_email_signals(subject=subject, body=body, sender=sender)

        if self._ml_adapter.is_loaded:
            try:
                return self._ml_adapter.predict(
                    subject=subject,
                    body=body,
                    sender=sender,
                    signals=signals,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception(
                    "ML prediction failed; falling back to rule_based_demo for this request: %s",
                    exc,
                )

        return self._fallback.predict(signals)


prediction_service = PredictionService()
