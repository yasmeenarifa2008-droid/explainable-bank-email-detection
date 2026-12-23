"""Automated API tests covering v2 ML integration, explainability, context, URL, safety, and uncertainty.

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
from app.services.prediction_service import (
    BaseEmailModelAdapter,
    PredictionResult,
    PredictionService,
    RuleBasedDemoClassifier,
)
from app.services.email_analyzer import EmailAnalysisSignals, analyze_email_signals
from app.schemas.email_schema import ExplanationItem


class EmailDetectionAPITestCase(unittest.TestCase):
    """End-to-end API contract, ML v2 integration, and validation tests."""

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

    def test_phishing_email_with_suspicious_url_and_otp(self) -> None:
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

        # Core contract fields
        self.assertEqual(data["prediction"], "FAKE")
        self.assertEqual(data["final_assessment"], "FAKE")
        self.assertEqual(data["prediction_source"], "ml_model")
        self.assertFalse(data["is_demo_fallback"])
        self.assertGreaterEqual(data["confidence"], 0.0)
        self.assertLessEqual(data["confidence"], 1.0)
        self.assertGreaterEqual(data["risk_score"], 50)
        self.assertGreaterEqual(len(data["explanations"]), 1)

        # Separated ML vs heuristic explanations
        self.assertIn("positive_fake_contributions", data["model_explanations"])
        self.assertGreaterEqual(len(data["heuristic_explanations"]), 1)

        # URL analysis & safety recommendations
        self.assertGreaterEqual(data["url_analysis"]["suspicious_url_count"], 1)
        self.assertEqual(data["url_analysis"]["highest_url_risk"], "High")
        self.assertGreaterEqual(len(data["safety_recommendations"]), 2)
        self.assertTrue(any("otp" in r.lower() for r in data["safety_recommendations"]))

    def test_phishing_raw_ip_url_detected_separately(self) -> None:
        payload = {
            "subject": "Unusual Card Charge Detected Now",
            "body": (
                "Your debit card was charged Rs. 28,500. To block this debit right away, "
                "log in at http://192.0.2.55/card-verify and enter your CVV."
            ),
            "sender": "no-reply@card-alert-desk.click",
        }
        response = self.client.post("/api/v1/analyze", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["final_assessment"], "FAKE")
        self.assertEqual(data["url_analysis"]["total_urls"], 1)
        self.assertEqual(data["url_analysis"]["highest_url_risk"], "High")
        evidence_text = " ".join(data["url_analysis"]["findings"][0]["evidence"]).lower()
        self.assertIn("ip address", evidence_text)

    def test_genuine_debit_alert_not_forced_fake(self) -> None:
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

        # Must NOT blindly force genuine debit notifications to FAKE
        self.assertIn(data["final_assessment"], {"GENUINE", "UNCERTAIN"})
        self.assertEqual(data["transaction_context"]["primary_context"], "debit")
        self.assertEqual(data["security_risk_score"], 0)
        self.assertEqual(data["url_analysis"]["suspicious_url_count"], 0)
        if data["final_assessment"] == "UNCERTAIN":
            self.assertGreaterEqual(len(data["uncertainty_reasons"]), 1)
        self.assertGreaterEqual(len(data["safety_recommendations"]), 2)

    def test_genuine_credit_and_statement_contexts_detected(self) -> None:
        credit_res = self.client.post(
            "/api/v1/analyze",
            json={
                "subject": "Account Credited - Salary Deposit",
                "body": "INR 62,500.00 has been credited to your account ending in 3318 via NEFT (Ref: NEFT26122399881). Available balance is INR 71,440.15.",
                "sender": "alerts@icicibank.com",
            },
        )
        self.assertEqual(credit_res.status_code, 200)
        credit_data = credit_res.json()
        self.assertEqual(credit_data["transaction_context"]["primary_context"], "credit")
        self.assertIn(credit_data["final_assessment"], {"GENUINE", "UNCERTAIN"})

        stmt_res = self.client.post(
            "/api/v1/analyze",
            json={
                "subject": "Quarterly Account Summary - Q4 2026",
                "body": "Attached summary covers account activity for account ending in 8820. Opening balance: USD 4,120.00. Closing balance: USD 4,580.45.",
                "sender": "statements@retailbank.example",
            },
        )
        self.assertEqual(stmt_res.status_code, 200)
        stmt_data = stmt_res.json()
        self.assertEqual(stmt_data["transaction_context"]["primary_context"], "statement_notification")
        self.assertEqual(stmt_data["final_assessment"], "GENUINE")

    def test_ordinary_corporate_email_is_genuine(self) -> None:
        payload = {
            "subject": "Monthly team meeting schedule",
            "body": (
                "Hi team, attached is the agenda for Thursday's project review at 10:30 AM "
                "in Conference Room B. Please share your status slides before Wednesday evening."
            ),
            "sender": "manager@company.com",
        }
        response = self.client.post("/api/v1/analyze", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["final_assessment"], "GENUINE")
        self.assertEqual(data["security_risk_score"], 0)
        self.assertGreater(data["confidence"], 0.9)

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

    def test_history_persists_rich_v2_fields(self) -> None:
        first = self.client.post(
            "/api/v1/analyze",
            json={
                "subject": "Your account has been debited",
                "body": "INR 500.00 debited from A/c XXXX1111. Ref No: TXN100001. We never ask for your UPI PIN or OTP.",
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

        history = self.client.get("/api/v1/history").json()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["subject"], "Second urgent alert")
        self.assertEqual(history[0]["url_analysis"]["suspicious_url_count"], 1)
        self.assertGreaterEqual(len(history[0]["safety_recommendations"]), 2)
        self.assertEqual(history[1]["transaction_context"]["primary_context"], "debit")

        limited = self.client.get("/api/v1/history?limit=1").json()
        self.assertEqual(len(limited), 1)

    def test_cors_preflight_for_vite_frontend(self) -> None:
        response = self.client.options(
            "/api/v1/analyze",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://127.0.0.1:5173")

    def test_rule_based_fallback_still_works(self) -> None:
        signals = analyze_email_signals(
            "URGENT",
            "Share your OTP at http://sbi-kyc-verify.xyz/login",
            "verify@gmail.com",
        )
        res = RuleBasedDemoClassifier().predict(signals)
        self.assertEqual(res.prediction, "FAKE")
        self.assertEqual(res.prediction_source, "rule_based_demo")
        self.assertTrue(res.is_demo_fallback)
        self.assertGreaterEqual(len(res.safety_recommendations), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
