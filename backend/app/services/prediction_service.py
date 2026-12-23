"""Prediction service with pluggable ML adapters and transparent demo fallback.

Adapter loading priority:
  1. V2MLModelAdapter     -> loads ml/artifacts/email_classifier_v2.joblib via ml/predict_v2.py
                             (TF-IDF word+char_wb + calibrated Logistic Regression + context/URL/uncertainty)
  2. JoblibMLModelAdapter -> loads optional sklearn Pipeline at backend/ml_artifacts/model.joblib
  3. RuleBasedDemoClassifier -> clearly labeled fallback if no trained model artifact is available
"""

from __future__ import annotations

import json
import logging
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from app.core.config import settings
from app.schemas.email_schema import ExplanationItem
from app.services.email_analyzer import EmailAnalysisSignals, analyze_email_signals
from app.services.explanation_service import build_ml_explanations, build_rule_explanations
from app.services.safety_service import build_safety_recommendations

logger = logging.getLogger(__name__)

AssessmentLabel = Literal["GENUINE", "FAKE", "UNCERTAIN"]
REPO_ROOT = Path(__file__).resolve().parents[3]
ML_DIR = REPO_ROOT / "ml"
V2_ARTIFACT_PATH = ML_DIR / "artifacts" / "email_classifier_v2.joblib"


@dataclass
class PredictionResult:
    """Unified output returned by any prediction backend."""

    prediction: AssessmentLabel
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

    model_prediction: AssessmentLabel | None = None
    model_confidence: float | None = None
    model_fake_probability: float | None = None
    security_risk_score: int | None = None
    final_assessment: AssessmentLabel | None = None
    uncertainty_reasons: list[str] = field(default_factory=list)
    model_explanations: dict[str, Any] = field(default_factory=dict)
    heuristic_explanations: list[ExplanationItem] = field(default_factory=list)
    transaction_context: dict[str, Any] = field(default_factory=dict)
    url_analysis: dict[str, Any] = field(default_factory=dict)
    safety_recommendations: list[str] = field(default_factory=list)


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


class V2MLModelAdapter(BaseEmailModelAdapter):
    """Adapter for the trained v2 word+char_wb TF-IDF + calibrated Logistic Regression model."""

    def __init__(self, model_path: Path = V2_ARTIFACT_PATH) -> None:
        self._model_path = model_path
        self._predict_fn: Any = None
        self._version: str = "v2-unloaded"
        self._loaded: bool = False

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    @property
    def model_version(self) -> str:
        return self._version

    def load(self) -> bool:
        self._loaded = False
        self._predict_fn = None

        if not self._model_path.exists():
            logger.info("V2 ML artifact not found at %s.", self._model_path)
            return False

        try:
            ml_dir_str = str(ML_DIR)
            if ml_dir_str not in sys.path:
                sys.path.insert(0, ml_dir_str)
            import predict_v2  # type: ignore[import-not-found]

            artifact = predict_v2.load_artifact(str(self._model_path))
            self._version = str(artifact.get("model_version", "tfidf-word_char-logreg-v2"))
            self._predict_fn = predict_v2.predict_email_v2
            self._loaded = True
            logger.info("Loaded trained v2 ML model '%s' from %s", self._version, self._model_path)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to load v2 ML model from %s: %s", self._model_path, exc)
            self._loaded = False
            return False

    def predict(
        self,
        subject: str,
        body: str,
        sender: str | None,
        signals: EmailAnalysisSignals,
    ) -> PredictionResult:
        if not self._loaded or self._predict_fn is None:
            raise RuntimeError("V2 ML model adapter is not loaded.")

        out = self._predict_fn(
            {"subject": subject, "body": body, "sender": sender or ""},
            model_path=self._model_path,
        )

        final_assessment: AssessmentLabel = out["final_assessment"]
        model_prediction: AssessmentLabel = out["model_prediction"]
        model_confidence = float(out["model_confidence"])
        model_fake_prob = float(out["model_fake_probability"])
        security_risk_score = int(out["security_risk_score"])

        heuristic_explanations = [
            ExplanationItem(
                feature=item["feature"],
                impact=item["impact"],
                reason=item["reason"],
                source=item.get("source", "security_heuristic"),
            )
            for item in out.get("heuristic_explanations", [])
        ]

        explanations = [
            ExplanationItem(
                feature=item["feature"],
                impact=item["impact"],
                reason=item["reason"],
                source=item.get("source"),
            )
            for item in out.get("explanations", [])
        ]

        sender_warnings = [
            w["reason"] for w in out.get("sender_warnings", []) if isinstance(w, dict) and w.get("reason")
        ]

        url_analysis = out.get("url_analysis") or {}
        suspicious_urls = [
            f"{item['url']} ({'; '.join(item.get('evidence', []))})"
            for item in url_analysis.get("findings", [])
            if item.get("suspicious")
        ]

        transaction_context = out.get("transaction_context") or {}
        safety_recommendations = build_safety_recommendations(
            final_assessment=final_assessment,
            transaction_context=transaction_context,
            url_analysis=url_analysis,
            sender_warnings=sender_warnings,
        )

        return PredictionResult(
            prediction=final_assessment,
            confidence=model_confidence,
            risk_score=security_risk_score,
            prediction_source="ml_model",
            model_version=str(out.get("model_version", self._version)),
            is_demo_fallback=False,
            explanations=explanations,
            indicators=list(out.get("indicators", [])),
            suspicious_phrases=signals.suspicious_phrases,
            suspicious_urls=suspicious_urls,
            sender_warnings=sender_warnings,
            model_prediction=model_prediction,
            model_confidence=model_confidence,
            model_fake_probability=model_fake_prob,
            security_risk_score=security_risk_score,
            final_assessment=final_assessment,
            uncertainty_reasons=list(out.get("uncertainty_reasons", [])),
            model_explanations=out.get("model_explanations") or {},
            heuristic_explanations=heuristic_explanations,
            transaction_context=transaction_context,
            url_analysis=url_analysis,
            safety_recommendations=safety_recommendations,
        )


class JoblibMLModelAdapter(BaseEmailModelAdapter):
    """Adapter for a scikit-learn Pipeline or (model, vectorizer) joblib artifact."""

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
        self._loaded = False
        self._model = None
        self._vectorizer = None

        if not self._model_path.exists():
            logger.info("Optional sklearn artifact not found at %s.", self._model_path)
            return False

        try:
            import joblib
        except ImportError:
            logger.warning("ML model exists at %s, but 'joblib' is not installed.", self._model_path)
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
            if hasattr(estimator, "coef_"):
                coef = estimator.coef_[0]
                row = vector.tocoo()
                contributions = [
                    (str(feature_names[idx]), float(val * coef[idx]))
                    for idx, val in zip(row.col, row.data)
                    if abs(float(val * coef[idx])) > 1e-6
                ]
                contributions.sort(key=lambda item: abs(item[1]), reverse=True)
                return contributions[:8]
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

        combined_text = "\n".join([p for p in (subject, body, sender) if p])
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
            fake_idx = next(
                (i for i, cls in enumerate(classes) if cls == self._fake_label or self._map_label(cls) == "FAKE"),
                None,
            )
            fake_prob = float(probs[fake_idx]) if fake_idx is not None else float(max(probs))

        if fake_prob is not None:
            fake_prob = max(0.0, min(1.0, fake_prob))
            risk_score = int(round(fake_prob * 100))
            confidence = round(fake_prob if prediction == "FAKE" else (1.0 - fake_prob), 4)
        else:
            risk_score = 80 if prediction == "FAKE" else 20
            confidence = 0.8

        attributions = self._extract_attributions(combined_text)
        explanations, indicators = build_ml_explanations(signals, prediction, attributions)
        recommendations = build_safety_recommendations(
            final_assessment=prediction,
            sender_warnings=signals.sender_warnings,
        )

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
            model_prediction=prediction,
            model_confidence=confidence,
            model_fake_probability=fake_prob,
            security_risk_score=risk_score,
            final_assessment=prediction,
            safety_recommendations=recommendations,
        )


class RuleBasedDemoClassifier:
    """Temporary transparent heuristic classifier used when no trained ML model is loaded."""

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
        distance = abs(risk_score - 50) / 50.0
        confidence = round(min(0.96, max(0.55, 0.55 + distance * 0.41)), 2)

        explanations, indicators = build_rule_explanations(signals, prediction)
        tagged = [
            ExplanationItem(
                feature=item.feature,
                impact=item.impact,
                reason=item.reason,
                source="security_heuristic",
            )
            for item in explanations
        ]
        recommendations = build_safety_recommendations(
            final_assessment=prediction,
            sender_warnings=signals.sender_warnings,
        )

        return PredictionResult(
            prediction=prediction,
            confidence=confidence,
            risk_score=risk_score,
            prediction_source=self.SOURCE,
            model_version=self.VERSION,
            is_demo_fallback=True,
            explanations=tagged,
            indicators=indicators,
            suspicious_phrases=signals.suspicious_phrases,
            suspicious_urls=signals.suspicious_urls,
            sender_warnings=signals.sender_warnings,
            security_risk_score=risk_score,
            final_assessment=prediction,
            heuristic_explanations=tagged,
            safety_recommendations=recommendations,
        )


class PredictionService:
    """Facade coordinating signal extraction, ML inference, and safe fallback."""

    def __init__(self, ml_adapter: BaseEmailModelAdapter | None = None) -> None:
        self._explicit_adapter = ml_adapter
        self._v2_adapter = V2MLModelAdapter()
        self._sklearn_adapter = JoblibMLModelAdapter(
            model_path=settings.MODEL_PATH,
            vectorizer_path=settings.VECTORIZER_PATH,
            metadata_path=settings.MODEL_METADATA_PATH,
        )
        self._fallback = RuleBasedDemoClassifier()

    @property
    def _active_ml_adapter(self) -> BaseEmailModelAdapter | None:
        if self._explicit_adapter is not None:
            return self._explicit_adapter if self._explicit_adapter.is_loaded else None
        if self._v2_adapter.is_loaded:
            return self._v2_adapter
        if self._sklearn_adapter.is_loaded:
            return self._sklearn_adapter
        return None

    def load_model(self) -> bool:
        if self._explicit_adapter is not None:
            return self._explicit_adapter.is_loaded
        if self._v2_adapter.load():
            return True
        return self._sklearn_adapter.load()

    @property
    def active_source(self) -> str:
        return "ml_model" if self._active_ml_adapter is not None else self._fallback.SOURCE

    @property
    def active_version(self) -> str:
        adapter = self._active_ml_adapter
        return adapter.model_version if adapter is not None else self._fallback.VERSION

    def predict(
        self,
        subject: str,
        body: str,
        sender: str | None = None,
    ) -> PredictionResult:
        signals = analyze_email_signals(subject=subject, body=body, sender=sender)
        adapter = self._active_ml_adapter

        if adapter is not None:
            try:
                return adapter.predict(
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
