# Backend — Explainable Bank Email Detection

FastAPI backend for detecting and explaining fake bank transaction emails.

> **Prediction Source Transparency**: When no trained ML model artifact is present in `backend/ml_artifacts/`, the API uses a clearly labeled temporary rule-based demo classifier (`prediction_source: "rule_based_demo"`, `is_demo_fallback: true`). It is **not** a trained ML model and no accuracy claims are made.

## Windows CMD Quick Start

```cmd
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Swagger UI: `http://127.0.0.1:8000/docs`

## Run Tests

```cmd
cd backend
venv\Scripts\python -m unittest discover -s tests -v
```
(Also compatible with `venv\Scripts\python -m pytest -v` when `pytest` is installed.)

## API Contract (For Frontend Teammate)

CORS is preconfigured for `http://localhost:5173`, `http://127.0.0.1:5173`, `http://localhost:3000`, and `http://127.0.0.1:3000`. Override with `CORS_ORIGINS` in `backend/.env`.

### 1. `GET /health`
```json
{
  "status": "healthy",
  "project": "Explainable Bank Email Detection"
}
```

### 2. `POST /api/v1/analyze`
Request:
```json
{
  "subject": "Your account has been debited",
  "body": "Your transaction was successful...",
  "sender": "alerts@example.com"
}
```
`sender` is optional (plain email or `"Display Name <email@domain.com>"`).

Response:
```json
{
  "prediction": "FAKE",
  "confidence": 0.94,
  "risk_score": 94,
  "explanations": [
    {
      "feature": "Urgent language",
      "impact": "High",
      "reason": "Urgent action phrasing detected ('immediately')."
    }
  ],
  "indicators": [
    "Suspicious link detected"
  ],
  "prediction_source": "rule_based_demo",
  "model_version": "demo-rules-v1",
  "is_demo_fallback": true,
  "suspicious_phrases": ["immediately"],
  "suspicious_urls": ["http://example.xyz/login (uses high-risk top-level domain, uses unencrypted HTTP link)"],
  "sender_warnings": [],
  "id": 1,
  "analyzed_at": "2026-12-23T06:35:00+00:00"
}
```

### 3. `GET /api/v1/history?limit=20`
Returns a JSON array of recent analyses from SQLite (newest first, `limit` between `1` and `100`).

### 4. `GET /docs`
Interactive Swagger UI documentation.

## ML Model Drop-in Integration (For ML Teammate)

No API route changes are required. Place trained scikit-learn artifacts inside `backend/ml_artifacts/`:

- **Option A (recommended)**: Single scikit-learn `Pipeline` (e.g. `TfidfVectorizer` + classifier) saved to `backend/ml_artifacts/model.joblib`
- **Option B**: Separate `backend/ml_artifacts/model.joblib` and `backend/ml_artifacts/vectorizer.joblib`
- **Optional metadata**: `backend/ml_artifacts/metadata.json`:
```json
{
  "model_version": "tfidf-logreg-v1",
  "fake_label": 1,
  "label_mapping": { "0": "GENUINE", "1": "FAKE" }
}
```

Install the optional ML dependencies inside `backend/venv`:
```cmd
venv\Scripts\pip install scikit-learn pandas numpy shap joblib
```

Restart Uvicorn. The backend will automatically switch to `prediction_source: "ml_model"` (`is_demo_fallback: false`) and combine model/SHAP attributions with static email indicators.
