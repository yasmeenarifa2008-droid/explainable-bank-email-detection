"""Automated API and ML adapter tests using an isolated temporary SQLite database.

Compatible with both:
  python -m unittest discover -s tests -v
  python -m pytest -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.connection import Base, get_db
from app.main import app
from app.schemas.email_schema import ExplanationItem
from app.services.email_analyzer import EmailAnalysisSignals
from app.services.prediction_service import (
    BaseEmailModelAdapter,
    PredictionResult,
    PredictionService,
)


class EmailDetectionAPITestCase(unittest.TestCase):
    """End-to-end API contract and validation tests."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        db_file = Path(self._tmp_dir.name) / "test_bank_emails.db"
        self._engine = create_engine(
            f"sqlite:///{db_file.as_posix()}",
            connect_args={"check_same_thread": False},
            future=True,
        )
        TestingSessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self._engine, future=True
        )
        Base.metadata.create_all(bind=self._engine)

        def override_get_db():
            db = TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self._client_ctx = TestClient(app)
        self.client = self._client_ctx.__enter__()

    def tearDown(self) -> None:
        self._client_ctx.__exit__(None, None, None)
        app.dependency_overrides.clear()
        self._engine.dispose()
        self._tmp_dir.cleanup()

    def test_health_endpoint(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "healthy",
                "project": "Explainable Bank Email Detection",
            },
        )

    def test_docs_endpoint(self) -> None:
        response = self.client.get("/docs")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Swagger UI", response.text)

    def test_analyze_fake_email_and_demo_source(self) -> None:
        payload = {
            "subject": "URGENT: Your bank account has been suspended!!",
            "body": (
                "Dear Customer, your account will be blocked within 24 hours due to failed KYC. "
                "Share your OTP and verify immediately at http://sbi-kyc-verify.xyz/login"
            ),
            "sender": "SBI Security Alerts <verify-alerts@gmail.com>",
        }
        response = self.client.post("/api/v1/analyze", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()

        # Core API contract fields
        self.assertEqual(data["prediction"], "FAKE")
        self.assertGreaterEqual(data["confidence"], 0.0)
        self.assertLessEqual(data["confidence"], 1.0)
        self.assertGreaterEqual(data["risk_score"], 50)
        self.assertLessEqual(data["risk_score"], 100)
        self.assertGreaterEqual(len(data["explanations"]), 1)
        for item in data["explanations"]:
            self.assertEqual(set(item.keys()), {"feature", "impact", "reason"})
        self.assertTrue(any("link" in ind.lower() for ind in data["indicators"]))

        # Transparent prediction source metadata
        self.assertEqual(data["prediction_source"], "rule_based_demo")
        self.assertTrue(data["is_demo_fallback"])
        self.assertEqual(data["model_version"], "demo-rules-v1")
        self.assertGreaterEqual(len(data["suspicious_phrases"]), 1)
        self.assertGreaterEqual(len(data["suspicious_urls"]), 1)
        self.assertGreaterEqual(len(data["sender_warnings"]), 1)
        self.assertIsInstance(data["id"], int)

    def test_analyze_genuine_email(self) -> None:
        payload = {
            "subject": "Your account has been debited",
            "body": (
                "INR 1,250.00 has been debited from your A/c XXXX4821 on 23-Dec-2026 "
                "towards Grocery Mart. Ref No: TXN987654321. Available balance is INR 14,320.50."
            ),
            "sender": "alerts@hdfcbank.com",
        }
        response = self.client.post("/api/v1/analyze", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertEqual(data["prediction"], "GENUINE")
        self.assertGreaterEqual(data["risk_score"], 0)
        self.assertLess(data["risk_score"], 50)
        self.assertGreaterEqual(data["confidence"], 0.0)
        self.assertLessEqual(data["confidence"], 1.0)
        self.assertEqual(data["prediction_source"], "rule_based_demo")
        self.assertTrue(data["is_demo_fallback"])

    def test_analyze_without_optional_sender(self) -> None:
        payload = {
            "subject": "Transaction alert for your card",
            "body": "USD 45.00 charged on card ending in 1234 at Coffee Shop. Ref ID: REF11223344.",
        }
        response = self.client.post("/api/v1/analyze", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn(data["prediction"], {"GENUINE", "FAKE"})
        self.assertTrue(any("sender" in w.lower() for w in data["sender_warnings"]))

    def test_analyze_display_name_official_sender_not_falsely_flagged(self) -> None:
        payload = {
            "subject": "HDFC Bank Alert: Debit Transaction",
            "body": "Rs. 500.00 debited from A/c XXXX9012. Txn ID: UTR5566778899.",
            "sender": "HDFC Bank <alerts@hdfcbank.com>",
        }
        response = self.client.post("/api/v1/analyze", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["sender_warnings"], [])

    def test_analyze_validation_errors(self) -> None:
        bad_payloads = [
            {"subject": "", "body": "Some text"},
            {"subject": "Valid subject", "body": "   "},
            {"subject": "Line1\r\nInjected", "body": "Body"},
            {"subject": "Valid", "body": "Body", "sender": "not-an-email"},
            {"subject": "Valid", "body": "Body", "sender": "alerts@example.com\nBcc: evil@x.com"},
        ]
        for bad_payload in bad_payloads:
            with self.subTest(payload=bad_payload):
                response = self.client.post("/api/v1/analyze", json=bad_payload)
                self.assertEqual(response.status_code, 422)

    def test_history_endpoint_ordering_and_limit(self) -> None:
        first = self.client.post(
            "/api/v1/analyze",
            json={
                "subject": "First alert",
                "body": "INR 100 debited from A/c XXXX1111. Ref No: TXN100001.",
                "sender": "alerts@mybank.com",
            },
        )
        second = self.client.post(
            "/api/v1/analyze",
            json={
                "subject": "Second urgent alert",
                "body": "Dear Customer, share your OTP immediately at http://bit.ly/fake-bank",
                "sender": "alert@gmail.com",
            },
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)

        history_res = self.client.get("/api/v1/history")
        self.assertEqual(history_res.status_code, 200)
        history = history_res.json()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["subject"], "Second urgent alert")
        self.assertEqual(history[1]["subject"], "First alert")

        limited = self.client.get("/api/v1/history?limit=1")
        self.assertEqual(limited.status_code, 200)
        self.assertEqual(len(limited.json()), 1)
        self.assertEqual(limited.json()[0]["subject"], "Second urgent alert")

    def test_cors_preflight_for_vite_frontend(self) -> None:
        response = self.client.options(
            "/api/v1/analyze",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://localhost:5173")

    def test_ml_adapter_interface_plugs_in_cleanly(self) -> None:
        class MockMLAdapter(BaseEmailModelAdapter):
            @property
            def is_loaded(self) -> bool:
                return True

            @property
            def model_version(self) -> str:
                return "mock-sklearn-v1"

            def predict(
                self,
                subject: str,
                body: str,
                sender: str | None,
                signals: EmailAnalysisSignals,
            ) -> PredictionResult:
                return PredictionResult(
                    prediction="FAKE",
                    confidence=0.91,
                    risk_score=91,
                    prediction_source="ml_model",
                    model_version=self.model_version,
                    is_demo_fallback=False,
                    explanations=[
                        ExplanationItem(
                            feature="ML term 'otp'",
                            impact="High",
                            reason="Model feature 'otp' pushed the prediction toward FAKE.",
                        )
                    ],
                    indicators=["Suspicious link detected"],
                    suspicious_phrases=signals.suspicious_phrases,
                    suspicious_urls=signals.suspicious_urls,
                    sender_warnings=signals.sender_warnings,
                )

        service = PredictionService(ml_adapter=MockMLAdapter())
        result = service.predict("Verify account", "Share your OTP now", "x@gmail.com")
        self.assertEqual(result.prediction, "FAKE")
        self.assertEqual(result.prediction_source, "ml_model")
        self.assertFalse(result.is_demo_fallback)
        self.assertEqual(result.model_version, "mock-sklearn-v1")
        self.assertEqual(service.active_source, "ml_model")


if __name__ == "__main__":
    unittest.main(verbosity=2)
