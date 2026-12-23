"""Diagnose neutral banking term bias in v1 and evaluate v1 on banking validation set."""

from __future__ import annotations

import json
import re
from pathlib import Path

import joblib
import pandas as pd

from predict import predict_email

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TRAIN_CSV = PROJECT_ROOT / "datasets" / "processed" / "train.csv"
BANK_VAL_CSV = PROJECT_ROOT / "datasets" / "validation" / "banking_validation_emails.csv"
V1_MODEL = PROJECT_ROOT / "ml" / "artifacts" / "email_classifier.joblib"

TERMS = [
    "account", "bank", "debited", "credited", "transaction", "ref", "alerts",
    "statement", "balance", "payment", "inr", "usd", "otp", "pin", "cvv",
    "verify", "suspended", "urgent", "immediately", "attached", "meeting",
]


def main() -> None:
    artifact = joblib.load(V1_MODEL)
    vocab = artifact["vocabulary"]
    coef = artifact["coef"]

    df = pd.read_csv(TRAIN_CSV).dropna(subset=["text", "label"])
    g_text = df.loc[df["label"] == 0, "text"].astype(str).str.lower()
    f_text = df.loc[df["label"] == 1, "text"].astype(str).str.lower()

    print("=== V1 NEUTRAL BANKING WORD BIAS IN TRAINING DATA ===")
    print(f"{'WORD':12s} | {'COEF':>7s} | {'GENUINE_DOC%':>12s} | {'FAKE_DOC%':>9s} | {'CLASS_SHARE_FAKE':>16s}")
    for w in TERMS:
        pat = rf"\b{re.escape(w)}\b"
        g_rate = float(g_text.str.contains(pat, regex=True).mean())
        f_rate = float(f_text.str.contains(pat, regex=True).mean())
        share = f_rate / (g_rate + f_rate + 1e-12)
        coef_str = f"{float(coef[vocab[w]]):+7.3f}" if w in vocab else "    OOV"
        print(f"{w:12s} | {coef_str} | {g_rate:11.2%} | {f_rate:8.2%} | {share:15.1%}")

    print("\n=== V1 BASELINE ON SEPARATE 24-CASE BANKING VALIDATION SET ===")
    val_df = pd.read_csv(BANK_VAL_CSV)
    tp = tn = fp = fn = 0
    for _, row in val_df.iterrows():
        res = predict_email(
            {"subject": row["subject"], "body": row["body"], "sender": row["sender"]},
            model_path=V1_MODEL,
        )
        pred_label = 1 if res["prediction"] == "FAKE" else 0
        true_label = int(row["label"])
        ok = pred_label == true_label
        if true_label == 1 and pred_label == 1:
            tp += 1
        elif true_label == 0 and pred_label == 0:
            tn += 1
        elif true_label == 0 and pred_label == 1:
            fp += 1
        else:
            fn += 1
        status = "OK" if ok else "ERR"
        print(f"[{status:3s}] {row['id']} ({row['category']:20s}) true={row['label_name']:7s} pred={res['prediction']:7s} risk={res['risk_score']:3d} conf={res['confidence']:.2f}")

    summary = {
        "total": len(val_df),
        "accuracy": round((tp + tn) / len(val_df), 4),
        "genuine_correct": tn,
        "genuine_false_positives": fp,
        "fake_correct": tp,
        "fake_false_negatives": fn,
        "genuine_fpr": round(fp / (tn + fp), 4),
    }
    print("\nV1 BANKING VALIDATION SUMMARY:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
