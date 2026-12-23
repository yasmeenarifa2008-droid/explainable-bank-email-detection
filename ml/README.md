# ML Pipeline — Explainable Detection of Fake Bank Transaction Emails

Baseline NLP classification and local explainability pipeline built on branch `data-ml`.

## Dataset Source & License
- **File:** `datasets/raw/Phishing_Email.csv` (`52,034,604` bytes, `18,650` raw rows)
- **Source:** Public Hugging Face mirror `zefang-liu/phishing-email-dataset` (originally published as the public Kaggle *Phishing Email Detection* corpus)
- **Why this dataset:** Contains actual email text (`Email Text`) labeled as `Phishing Email` / `Safe Email` (`Email Type`) — **not** tabular financial transaction fraud records.
- **License:** **LGPL-3.0** (as listed on the dataset repository)
- **Note:** No local Kaggle API credentials (`~/.kaggle/kaggle.json`, `KAGGLE_USERNAME`, or `KAGGLE_API_TOKEN`) were present in this environment, so the public CSV mirror was downloaded directly without authentication. Raw and processed CSVs are excluded from git via `datasets/.gitignore`.

## Directory Structure
```
datasets/
  .gitignore
  raw/Phishing_Email.csv                  # Untouched original dataset
  processed/
    cleaned_emails.csv                    # Cleaned, deduplicated corpus
    train.csv                             # Stratified 80% split (14,006 rows)
    test.csv                              # Stratified 20% split (3,502 rows)
    preprocessing_summary.json            # Full audit log & leak check
ml/
  preprocess.py                           # Cleaning, deduplication & stratified split
  train.py                                # TF-IDF + Balanced Logistic Regression trainer
  predict.py                              # Inference + local coefficient explainability
  requirements.txt                        # Runtime dependencies
  README.md                               # This guide
  artifacts/
    email_classifier.joblib               # Trained portable artifact
    metadata.json                         # Model version, label map & metrics summary
    evaluation_metrics.json               # Full held-out evaluation report
    top_features.json                     # Top global FAKE/GENUINE terms
```

## Runtime Note (scikit-learn Host Policy)
- On this Windows Python 3.14 machine, Windows Application Control blocked compiled `scikit-learn 1.10.0` `.pyd` extensions (`_argkmin`, `_vector_sentinel`).
- Therefore, `ml/train.py` trains the **mathematically equivalent** model using **NumPy + SciPy (`scipy.sparse` + `scipy.optimize.minimize` with `L-BFGS-B`)**: TF-IDF (1–2 word n-grams, `max_features=25000`, `min_df=2`, `sublinear_tf`, smooth IDF, L2 normalization) + class-balanced L2 Logistic Regression (`C=1.5`).
- The artifact saved to `ml/artifacts/email_classifier.joblib` is a **portable dictionary** of pure Python/NumPy primitives (no custom pickled classes), so it unpickles cleanly without `scikit-learn` version conflicts.

## Preprocessing Summary (`datasets/processed/preprocessing_summary.json`)
- Raw records: `18,650`
- Dropped empty/null: `19`
- Dropped too short (`< 10` chars): `538`
- Dropped invalid labels: `0`
- Dropped conflicting-label duplicates: `0`
- Dropped exact normalized duplicates (before split): `585`
- Final clean records: `17,508` (`GENUINE`: `10,975`, `FAKE`: `6,533`)
- Stratified 80/20 split (`random_state=42`): `train = 14,006`, `test = 3,502`
- Train/test duplicate leak count: **`0`**

## Baseline Evaluation Results (`ml/artifacts/evaluation_metrics.json`)
Evaluated on the held-out `3,502` deduplicated test emails (real results, not fabricated):

| Metric | Value |
|---|---|
| Accuracy | `0.9832` |
| Precision (`FAKE`) | `0.9685` |
| Recall (`FAKE`) | `0.9870` |
| F1-score (`FAKE`) | `0.9776` |

Confusion Matrix (`0 = GENUINE`, `1 = FAKE`):
```
                 Predicted GENUINE    Predicted FAKE
Actual GENUINE         2153                 42
Actual FAKE              17               1290
```

> **Important Limitation / Domain Shift Finding**: While the baseline scores `98.32%` on the held-out general email corpus, testing a *genuine* bank debit alert (`"Your account has been debited ... A/c XXXX4821 ... Ref No: TXN987654321"`) was flagged as `FAKE` (`risk_score: 90`) because the general corpus's ham emails are mostly corporate work emails, causing neutral banking words (`account`, `bank`, `ref`) to carry positive `FAKE` weights. **Do not claim production-grade bank-specific accuracy**; adding real genuine bank transaction alert emails to future training data (and combining ML with URL/sender verification) is the recommended next step.

## Confidence vs. Risk Score
In `ml/predict.py`:
- `risk_score = int(round(P(FAKE | email) * 100))` (`0` = very safe, `100` = very likely fake)
- `confidence = round(P(predicted_class | email), 4)` (probability of the returned verdict — so a strongly genuine email has low `risk_score` and high `confidence`).

## Commands to Reproduce (Windows CMD)
```cmd
pip install -r ml\requirements.txt
python ml\preprocess.py
python ml\train.py
python ml\predict.py
```

## Backend Integration Notes (Without Modifying `backend/`)
The existing backend (`backend/app/services/prediction_service.py`) loads `backend/ml_artifacts/model.joblib` via `JoblibMLModelAdapter`, which expects a scikit-learn `Pipeline` exposing `.predict()` and `.predict_proba()`.

Because this environment's Windows Application Control blocked `scikit-learn 1.10.0` `.pyd` files, `ml/artifacts/email_classifier.joblib` (v1) and `ml/artifacts/email_classifier_v2.joblib` (v2) are stored as portable NumPy/SciPy dictionaries instead of pickled `sklearn.pipeline.Pipeline` objects.

To integrate into `backend/` later (with the backend developer's approval), there are two clean options:
1. **Use `ml/predict_v2.py` (recommended) inside a small `BaseEmailModelAdapter` subclass** in `backend/app/services/prediction_service.py` calling `ml.predict_v2.predict_email_v2({"subject": subject, "body": body, "sender": sender})` so the backend receives separated `model_prediction`, `model_confidence`, `security_risk_score`, `final_assessment` (including `UNCERTAIN`), transaction context, and URL inspection.
2. **Re-run training on a machine where `scikit-learn` loads normally** as an `sklearn.pipeline.Pipeline` (`TfidfVectorizer` + `LogisticRegression`) and copy the resulting file to `backend/ml_artifacts/model.joblib` + metadata to `backend/ml_artifacts/metadata.json`.

## V2 Domain-Shift & Reliability Improvements (V1 Preserved)
All v1 files remain untouched. V2 adds:
- `datasets/validation/banking_validation_emails.csv` — 24 **curated synthetic test cases** (12 `GENUINE`, 12 `FAKE`; strictly separate from training/test splits, never represented as real-world collected data).
- `ml/diagnose_v1.py` — quantifies neutral banking word bias in `train.csv` (`account`, `bank`, `ref`, `payment`, `transaction` skewed `FAKE`; `debited`, `otp`, `inr`, `cvv` were OOV).
- `ml/context_analyzer.py` — classifies `debit`, `credit`, `payment_confirmation`, `transaction_failure`, `statement_notification`, and `account_verification` contexts and distinguishes coercive OTP/PIN requests from anti-phishing safety advisories.
- `ml/url_analyzer.py` — static offline URL inspection (raw IP, shortener, `@` userinfo, punycode, risky TLD, bank-domain mismatch, HTTP) with cautious evidence-backed language.
- `ml/train_v2.py` — compares 6 word vs. word+`char_wb` TF-IDF Logistic Regression configs and applies temperature scaling (`T=0.4516`) only after internal calibration fold log-loss improved (`0.08978 -> 0.05255`).
- `ml/predict_v2.py` — separates `model_prediction`, `model_confidence`, `security_risk_score`, and `final_assessment` (including `UNCERTAIN`), plus separated `model_explanations` vs `heuristic_explanations`.
- `ml/evaluate_v2.py` — benchmarks v1 vs. v2 raw ML vs. v2 + context/uncertainty on the 24-case banking set (`ml/artifacts/banking_validation_report_v2.json`).

### V2 Evaluation Summary
- **General held-out test (`3,502` emails):** Accuracy `0.9866`, Precision (`FAKE`) `0.9869`, Recall (`FAKE`) `0.9770`, F1 (`FAKE`) `0.9819`, False Positives `17` (down from `42` in v1), Brier `0.01069`, Log-Loss `0.04108`.
- **Synthetic banking validation (`24` cases):**
  - V1 raw ML: `12/12` fake caught, `9/12` genuine falsely flagged (`75%` FPR)
  - V2 raw ML: `12/12` fake caught, `9/12` genuine falsely flagged (`75%` FPR) — proves domain shift cannot be solved by text hyperparameters alone
  - V2 + context & `UNCERTAIN`: `12/12` fake caught (`100%`), **`0/12` decisive genuine false positives (`0%`)**, `2` genuine cleared, `10` genuine surfaced as `UNCERTAIN` for honest manual verification without bank-name whitelisting.
