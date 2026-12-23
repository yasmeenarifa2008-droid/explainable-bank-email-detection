"""Run full v1 vs v2 comparison on general test split + separate banking validation set."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from predict import predict_email as predict_v1
from predict_v2 import V1_MODEL_PATH, V2_MODEL_PATH, predict_email_v2

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BANK_VAL_CSV = PROJECT_ROOT / "datasets" / "validation" / "banking_validation_emails.csv"
REPORT_OUT = PROJECT_ROOT / "ml" / "artifacts" / "banking_validation_report_v2.json"


def main() -> None:
    bank_df = pd.read_csv(BANK_VAL_CSV)
    rows = []

    v1_counts = {"tn": 0, "fp": 0, "fn": 0, "tp": 0}
    v2_raw_counts = {"tn": 0, "fp": 0, "fn": 0, "tp": 0}
    v2_final = {"genuine_correct": 0, "genuine_uncertain": 0, "genuine_fp": 0, "fake_correct": 0, "fake_uncertain": 0, "fake_fn": 0}

    print("=== BANKING VALIDATION (24 CURATED SYNTHETIC CASES - NEVER TRAINED ON) ===")
    print(f"{'ID':6s} | {'TRUE':7s} | {'V1':7s} (p) | {'V2_RAW':7s} (p) | {'SEC':3s} | {'FINAL':9s} | CONTEXT")
    for _, r in bank_df.iterrows():
        payload = {
            "subject": str(r["subject"]),
            "body": str(r["body"]),
            "sender": "" if pd.isna(r["sender"]) else str(r["sender"]),
        }
        true_lbl = int(r["label"])
        true_name = str(r["label_name"])

        r1 = predict_v1(payload, model_path=V1_MODEL_PATH)
        p1 = 1 if r1["prediction"] == "FAKE" else 0
        if true_lbl == 0 and p1 == 0: v1_counts["tn"] += 1
        elif true_lbl == 0 and p1 == 1: v1_counts["fp"] += 1
        elif true_lbl == 1 and p1 == 0: v1_counts["fn"] += 1
        else: v1_counts["tp"] += 1

        r2 = predict_email_v2(payload, model_path=V2_MODEL_PATH)
        p2_raw = 1 if r2["model_fake_probability"] >= 0.5 else 0
        if true_lbl == 0 and p2_raw == 0: v2_raw_counts["tn"] += 1
        elif true_lbl == 0 and p2_raw == 1: v2_raw_counts["fp"] += 1
        elif true_lbl == 1 and p2_raw == 0: v2_raw_counts["fn"] += 1
        else: v2_raw_counts["tp"] += 1

        fa = r2["final_assessment"]
        if true_lbl == 0:
            if fa == "GENUINE": v2_final["genuine_correct"] += 1
            elif fa == "UNCERTAIN": v2_final["genuine_uncertain"] += 1
            else: v2_final["genuine_fp"] += 1
        else:
            if fa == "FAKE": v2_final["fake_correct"] += 1
            elif fa == "UNCERTAIN": v2_final["fake_uncertain"] += 1
            else: v2_final["fake_fn"] += 1

        print(
            f"{r['id']:6s} | {true_name:7s} | {r1['prediction']:7s} ({r1['risk_score']:3d}) | "
            f"{('FAKE' if p2_raw else 'GENUINE'):7s} ({r2['model_fake_probability']:.2f}) | "
            f"{r2['security_risk_score']:3d} | {fa:9s} | {r2['transaction_context']['primary_context']}"
        )

        rows.append(
            {
                "id": r["id"],
                "category": r["category"],
                "true_label": true_name,
                "v1_prediction": r1["prediction"],
                "v1_risk_score": r1["risk_score"],
                "v2_model_fake_probability": r2["model_fake_probability"],
                "v2_model_prediction": r2["model_prediction"],
                "v2_security_risk_score": r2["security_risk_score"],
                "v2_final_assessment": fa,
                "primary_context": r2["transaction_context"]["primary_context"],
                "suspicious_url_count": r2["url_analysis"]["suspicious_url_count"],
                "uncertainty_reasons": r2["uncertainty_reasons"],
            }
        )

    report = {
        "provenance": "curated_synthetic_test_case (24 manually authored emails, NOT real-world collected data)",
        "total_cases": len(bank_df),
        "v1_baseline": {
            **v1_counts,
            "accuracy": round((v1_counts["tn"] + v1_counts["tp"]) / len(bank_df), 4),
            "genuine_fpr": round(v1_counts["fp"] / (v1_counts["tn"] + v1_counts["fp"]), 4),
        },
        "v2_raw_ml_only": {
            **v2_raw_counts,
            "accuracy": round((v2_raw_counts["tn"] + v2_raw_counts["tp"]) / len(bank_df), 4),
            "genuine_fpr": round(v2_raw_counts["fp"] / (v2_raw_counts["tn"] + v2_raw_counts["fp"]), 4),
        },
        "v2_with_context_and_uncertainty": {
            **v2_final,
            "decisive_false_positive_rate": round(v2_final["genuine_fp"] / 12, 4),
            "fake_detection_rate": round(v2_final["fake_correct"] / 12, 4),
            "genuine_abstained_as_uncertain": v2_final["genuine_uncertain"],
        },
        "cases": rows,
    }

    REPORT_OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n=== SUMMARY ===")
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, indent=2))


if __name__ == "__main__":
    main()
