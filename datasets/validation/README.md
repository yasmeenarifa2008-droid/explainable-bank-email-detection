# Banking Email Validation Dataset

- **File:** `datasets/validation/banking_validation_emails.csv`
- **Provenance:** **`curated_synthetic_test_case`** — these 24 emails are **manually authored synthetic test cases**, NOT real-world collected bank emails, and are kept **100% separate** from `datasets/raw/` and `datasets/processed/` (never used during training!).
- **Purpose:** Stress-test domain shift between the general `Phishing_Email.csv` training corpus and realistic bank transaction notification categories.
- **Categories (12 `GENUINE`, 12 `FAKE`):**
  - `genuine_debit` (3)
  - `genuine_credit` (3)
  - `genuine_confirmation` (3)
  - `genuine_statement` (3)
  - `fake_debit` (3)
  - `fake_txn_failure` (3)
  - `fake_suspension` (3)
  - `fake_otp_credential` (3)
- **Safety note:** All fake URLs use non-routable/fictional hostnames (`example`, RFC 5737 `192.0.2.55`, or illustrative TLD patterns) strictly for static offline analysis.
