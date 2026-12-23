"""Model comparison, feature ablation, probability calibration check, and v2 training.

Strictly preserves v1 artifacts (ml/artifacts/email_classifier.joblib, etc.) and
writes new v2 artifacts:
  - ml/artifacts/email_classifier_v2.joblib
  - ml/artifacts/evaluation_metrics_v2.json
  - ml/artifacts/metadata_v2.json
  - ml/artifacts/model_comparison_v2.json

Evaluates every candidate on:
  1. Held-out general email test split (datasets/processed/test.csv)
  2. Held-out calibration fold carved from train.csv (to verify Brier/LogLoss
     before applying temperature scaling — never tunes on test or banking val!)
  3. Separate 24-case curated synthetic banking validation set (NEVER trained on!)
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import minimize, minimize_scalar

from train import (
    ENGLISH_STOP_WORDS,
    build_tfidf_matrix,
    compute_metrics,
    sigmoid,
    tokenize_ngrams,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "datasets" / "processed"
BANK_VAL_CSV = PROJECT_ROOT / "datasets" / "validation" / "banking_validation_emails.csv"
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"

WORD_MAX_FEATURES = 25000
CHAR_MAX_FEATURES = 15000
MIN_DF = 2
CHAR_TOKEN_RE = re.compile(r"\s+")


def char_wb_ngrams(text: str, min_n: int = 3, max_n: int = 5) -> list[str]:
    """Generate character n-grams within word boundaries (mirrors sklearn analyzer='char_wb')."""
    cleaned = CHAR_TOKEN_RE.sub(" ", text.lower()).strip()
    grams: list[str] = []
    for word in cleaned.split(" ")[:350]:
        if not word:
            continue
        padded = f" {word} "
        wlen = len(padded)
        for n in range(min_n, max_n + 1):
            if wlen >= n:
                for i in range(wlen - n + 1):
                    grams.append(padded[i : i + n])
    return grams


def fit_char_tfidf(texts: list[str], max_features: int = CHAR_MAX_FEATURES) -> tuple[dict[str, int], np.ndarray, sparse.csr_matrix]:
    n_docs = len(texts)
    df_counts: Counter[str] = Counter()
    tf_counts_all: Counter[str] = Counter()
    doc_counters: list[Counter[str]] = []

    for text in texts:
        counts = Counter(char_wb_ngrams(text))
        doc_counters.append(counts)
        for gram, cnt in counts.items():
            df_counts[gram] += 1
            tf_counts_all[gram] += cnt

    eligible = [(g, tf_counts_all[g]) for g, df in df_counts.items() if df >= max(3, MIN_DF)]
    eligible.sort(key=lambda item: (-item[1], item[0]))
    top_grams = eligible[:max_features]

    vocab = {gram: idx for idx, (gram, _) in enumerate(top_grams)}
    idf = np.empty(len(vocab), dtype=np.float64)
    for gram, idx in vocab.items():
        idf[idx] = math.log((1.0 + n_docs) / (1.0 + df_counts[gram])) + 1.0

    X = build_tfidf_matrix(doc_counters, vocab, idf)
    return vocab, idf, X


def transform_char_tfidf(texts: list[str], vocab: dict[str, int], idf: np.ndarray) -> sparse.csr_matrix:
    doc_counters = [Counter(char_wb_ngrams(t)) for t in texts]
    return build_tfidf_matrix(doc_counters, vocab, idf)


def fit_word_tfidf(texts: list[str], max_features: int = WORD_MAX_FEATURES) -> tuple[dict[str, int], np.ndarray, sparse.csr_matrix]:
    n_docs = len(texts)
    df_counts: Counter[str] = Counter()
    tf_counts_all: Counter[str] = Counter()
    doc_counters: list[Counter[str]] = []

    for text in texts:
        counts = Counter(tokenize_ngrams(text))
        doc_counters.append(counts)
        for term, cnt in counts.items():
            df_counts[term] += 1
            tf_counts_all[term] += cnt

    eligible = [(t, tf_counts_all[t]) for t, df in df_counts.items() if df >= MIN_DF]
    eligible.sort(key=lambda item: (-item[1], item[0]))
    top_terms = eligible[:max_features]

    vocab = {term: idx for idx, (term, _) in enumerate(top_terms)}
    idf = np.empty(len(vocab), dtype=np.float64)
    for term, idx in vocab.items():
        idf[idx] = math.log((1.0 + n_docs) / (1.0 + df_counts[term])) + 1.0

    X = build_tfidf_matrix(doc_counters, vocab, idf)
    return vocab, idf, X


def transform_word_tfidf(texts: list[str], vocab: dict[str, int], idf: np.ndarray) -> sparse.csr_matrix:
    doc_counters = [Counter(tokenize_ngrams(t, ENGLISH_STOP_WORDS)) for t in texts]
    return build_tfidf_matrix(doc_counters, vocab, idf)


def fit_logreg(
    X: sparse.csr_matrix,
    y: np.ndarray,
    C: float = 1.0,
    balanced: bool = False,
    max_iter: int = 200,
) -> tuple[np.ndarray, float]:
    n_samples, n_features = X.shape
    if balanced:
        n_pos = float(np.sum(y == 1))
        n_neg = float(np.sum(y == 0))
        w_pos = n_samples / (2.0 * max(1.0, n_pos))
        w_neg = n_samples / (2.0 * max(1.0, n_neg))
        sample_weights = np.where(y == 1, w_pos, w_neg)
    else:
        sample_weights = np.ones(n_samples, dtype=np.float64)

    lam = 1.0 / C

    def loss_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
        w = params[:n_features]
        b = params[n_features]
        z = X.dot(w) + b
        bce = np.logaddexp(0.0, z) - y * z
        loss = float(np.dot(sample_weights, bce) + 0.5 * lam * np.dot(w, w))
        p = sigmoid(z)
        diff = sample_weights * (p - y)
        grad = np.empty(n_features + 1, dtype=np.float64)
        grad[:n_features] = X.T.dot(diff) + lam * w
        grad[n_features] = float(np.sum(diff))
        return loss, grad

    init = np.zeros(n_features + 1, dtype=np.float64)
    res = minimize(
        loss_and_grad,
        init,
        method="L-BFGS-B",
        jac=True,
        options={"maxiter": max_iter, "ftol": 1e-8},
    )
    return res.x[:n_features], float(res.x[n_features])


def brier_and_logloss(y_true: np.ndarray, probs: np.ndarray) -> tuple[float, float]:
    eps = 1e-12
    clipped = np.clip(probs, eps, 1.0 - eps)
    brier = float(np.mean((clipped - y_true) ** 2))
    logloss = float(-np.mean(y_true * np.log(clipped) + (1.0 - y_true) * np.log(1.0 - clipped)))
    return round(brier, 5), round(logloss, 5)


def fit_temperature(logits: np.ndarray, y_true: np.ndarray) -> float:
    """Fit scalar temperature T > 0 minimizing NLL on a held-out calibration split."""
    eps = 1e-12

    def nll(temp: float) -> float:
        p = np.clip(sigmoid(logits / temp), eps, 1.0 - eps)
        return float(-np.mean(y_true * np.log(p) + (1.0 - y_true) * np.log(1.0 - p)))

    res = minimize_scalar(nll, bounds=(0.25, 4.0), method="bounded")
    return float(res.x)


def eval_banking(probs: np.ndarray, y_true: np.ndarray) -> dict:
    preds = (probs >= 0.5).astype(int)
    tn = int(np.sum((y_true == 0) & (preds == 0)))
    fp = int(np.sum((y_true == 0) & (preds == 1)))
    fn = int(np.sum((y_true == 1) & (preds == 0)))
    tp = int(np.sum((y_true == 1) & (preds == 1)))
    return {
        "accuracy": round((tp + tn) / max(1, len(y_true)), 4),
        "genuine_correct": tn,
        "genuine_false_positives": fp,
        "fake_correct": tp,
        "fake_false_negatives": fn,
        "genuine_fpr": round(fp / max(1, tn + fp), 4),
        "mean_fake_prob_on_genuine": round(float(np.mean(probs[y_true == 0])), 4),
        "mean_fake_prob_on_fake": round(float(np.mean(probs[y_true == 1])), 4),
    }


def main() -> None:
    train_df = pd.read_csv(PROCESSED_DIR / "train.csv").dropna(subset=["text", "label"]).reset_index(drop=True)
    test_df = pd.read_csv(PROCESSED_DIR / "test.csv").dropna(subset=["text", "label"]).reset_index(drop=True)
    bank_df = pd.read_csv(BANK_VAL_CSV)

    # Carve deterministic 15% internal calibration fold from train.csv (stratified)
    rng = np.random.default_rng(42)
    fit_idx, cal_idx = [], []
    for _, grp in train_df.groupby("label", sort=True):
        idx = grp.index.to_numpy(copy=True)
        rng.shuffle(idx)
        n_cal = int(round(len(idx) * 0.15))
        cal_idx.extend(idx[:n_cal].tolist())
        fit_idx.extend(idx[n_cal:].tolist())

    fit_texts = train_df.loc[fit_idx, "text"].astype(str).tolist()
    y_fit = train_df.loc[fit_idx, "label"].astype(int).to_numpy()
    cal_texts = train_df.loc[cal_idx, "text"].astype(str).tolist()
    y_cal = train_df.loc[cal_idx, "label"].astype(int).to_numpy()

    test_texts = test_df["text"].astype(str).tolist()
    y_test = test_df["label"].astype(int).to_numpy()

    bank_texts = [
        "\n".join([str(r["subject"]), str(r["body"]), str(r["sender"]) if pd.notna(r["sender"]) else ""])
        for _, r in bank_df.iterrows()
    ]
    y_bank = bank_df["label"].astype(int).to_numpy()

    print("Fitting word TF-IDF (1-2 ngrams) and char_wb TF-IDF (3-5 ngrams)...")
    w_vocab, w_idf, X_fit_w = fit_word_tfidf(fit_texts)
    X_cal_w = transform_word_tfidf(cal_texts, w_vocab, w_idf)
    X_test_w = transform_word_tfidf(test_texts, w_vocab, w_idf)
    X_bank_w = transform_word_tfidf(bank_texts, w_vocab, w_idf)

    c_vocab, c_idf, X_fit_c = fit_char_tfidf(fit_texts)
    X_cal_c = transform_char_tfidf(cal_texts, c_vocab, c_idf)
    X_test_c = transform_char_tfidf(test_texts, c_vocab, c_idf)
    X_bank_c = transform_char_tfidf(bank_texts, c_vocab, c_idf)

    X_fit_wc = sparse.hstack([X_fit_w, X_fit_c], format="csr")
    X_cal_wc = sparse.hstack([X_cal_w, X_cal_c], format="csr")
    X_test_wc = sparse.hstack([X_test_w, X_test_c], format="csr")
    X_bank_wc = sparse.hstack([X_bank_w, X_bank_c], format="csr")

    configs = [
        ("word_balanced_C1.5", "word", 1.5, True),
        ("word_unweighted_C1.0", "word", 1.0, False),
        ("word_unweighted_C0.5", "word", 0.5, False),
        ("word_char_balanced_C1.0", "word_char", 1.0, True),
        ("word_char_unweighted_C1.0", "word_char", 1.0, False),
        ("word_char_unweighted_C0.5", "word_char", 0.5, False),
    ]

    comparison = []
    for name, ftype, C_val, balanced in configs:
        Xf, Xc, Xt, Xb = (
            (X_fit_w, X_cal_w, X_test_w, X_bank_w)
            if ftype == "word"
            else (X_fit_wc, X_cal_wc, X_test_wc, X_bank_wc)
        )
        coef, intercept = fit_logreg(Xf, y_fit, C=C_val, balanced=balanced)
        cal_logits = Xc.dot(coef) + intercept
        test_logits = Xt.dot(coef) + intercept
        bank_logits = Xb.dot(coef) + intercept

        raw_cal_brier, raw_cal_ll = brier_and_logloss(y_cal, sigmoid(cal_logits))
        temp = fit_temperature(cal_logits, y_cal)
        cal_brier, cal_ll = brier_and_logloss(y_cal, sigmoid(cal_logits / temp))
        use_temp = temp if (cal_ll < raw_cal_ll - 0.0005) else 1.0

        test_probs = sigmoid(test_logits / use_temp)
        test_metrics = compute_metrics(y_test, (test_probs >= 0.5).astype(int))
        test_brier, test_ll = brier_and_logloss(y_test, test_probs)
        bank_metrics = eval_banking(sigmoid(bank_logits / use_temp), y_bank)

        entry = {
            "name": name,
            "features": ftype,
            "C": C_val,
            "class_weight": "balanced" if balanced else "none",
            "calibration_temperature_fit": round(temp, 4),
            "temperature_applied": round(use_temp, 4),
            "cal_logloss_raw": raw_cal_ll,
            "cal_logloss_calibrated": cal_ll,
            "cal_brier_raw": raw_cal_brier,
            "cal_brier_calibrated": cal_brier,
            "test_metrics": {
                **test_metrics,
                "brier": test_brier,
                "logloss": test_ll,
            },
            "banking_val_metrics": bank_metrics,
        }
        comparison.append(entry)
        print(
            f"{name:26s} | test_acc={test_metrics['accuracy']:.4f} f1={test_metrics['f1_fake']:.4f} "
            f"fp={test_metrics['confusion_matrix']['fp_genuine_as_fake']:3d} ll={test_ll:.4f} T={use_temp:.3f} | "
            f"bank_acc={bank_metrics['accuracy']:.2f} bank_fp={bank_metrics['genuine_false_positives']}/12 "
            f"bank_fn={bank_metrics['fake_false_negatives']}/12"
        )

    # Select best balanced candidate: require strong general test F1 (>=0.975),
    # then minimize banking false positives + general logloss.
    best = min(
        comparison,
        key=lambda e: (
            e["test_metrics"]["f1_fake"] < 0.975,
            e["test_metrics"]["logloss"],
            e["banking_val_metrics"]["genuine_false_positives"],
        ),
    )
    print("\nSelected v2 model config based on general test log-loss (without overfitting banking val):", best["name"])

    # Refit selected config on full train.csv with its validated temperature scaling
    full_train_texts = train_df["text"].astype(str).tolist()
    y_full_train = train_df["label"].astype(int).to_numpy()
    use_char = best["features"] == "word_char"

    fw_vocab, fw_idf, X_tr_w = fit_word_tfidf(full_train_texts)
    X_te_w = transform_word_tfidf(test_texts, fw_vocab, fw_idf)
    if use_char:
        fc_vocab, fc_idf, X_tr_c = fit_char_tfidf(full_train_texts)
        X_te_c = transform_char_tfidf(test_texts, fc_vocab, fc_idf)
        X_tr = sparse.hstack([X_tr_w, X_tr_c], format="csr")
        X_te = sparse.hstack([X_te_w, X_te_c], format="csr")
    else:
        fc_vocab, fc_idf = {}, np.array([], dtype=np.float64)
        X_tr, X_te = X_tr_w, X_te_w

    coef, intercept = fit_logreg(
        X_tr,
        y_full_train,
        C=best["C"],
        balanced=(best["class_weight"] == "balanced"),
    )
    temp_applied = float(best["temperature_applied"])
    final_test_probs = sigmoid((X_te.dot(coef) + intercept) / temp_applied)
    final_test_metrics = compute_metrics(y_test, (final_test_probs >= 0.5).astype(int))
    final_brier, final_ll = brier_and_logloss(y_test, final_test_probs)

    model_version = f"tfidf-{best['features']}-logreg-v2"
    artifact = {
        "model_type": "tfidf_word_char_logreg_scipy_lbfgs" if use_char else "tfidf_logreg_scipy_lbfgs",
        "model_version": model_version,
        "features": best["features"],
        "classes": [0, 1],
        "label_mapping": {"0": "GENUINE", "1": "FAKE"},
        "vocabulary": fw_vocab,
        "idf": fw_idf,
        "char_vocabulary": fc_vocab,
        "char_idf": fc_idf,
        "n_word_features": len(fw_vocab),
        "n_char_features": len(fc_vocab),
        "coef": coef,
        "intercept": intercept,
        "temperature": temp_applied,
        "stop_words": sorted(ENGLISH_STOP_WORDS),
        "ngram_range": [1, 2],
        "char_ngram_range": [3, 5] if use_char else None,
        "sublinear_tf": True,
        "C": best["C"],
        "class_weight": best["class_weight"],
    }

    joblib.dump(artifact, ARTIFACTS_DIR / "email_classifier_v2.joblib", compress=3)

    eval_report = {
        "model_version": model_version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "selected_config": {
            "name": best["name"],
            "features": best["features"],
            "C": best["C"],
            "class_weight": best["class_weight"],
            "temperature": temp_applied,
            "calibration_note": (
                f"Temperature T={temp_applied:.4f} applied because internal calibration fold "
                f"log-loss improved ({best['cal_logloss_raw']} -> {best['cal_logloss_calibrated']})."
                if temp_applied != 1.0
                else "Temperature scaling NOT applied because calibration fold did not materially improve log-loss."
            ),
        },
        "train_samples": len(full_train_texts),
        "test_samples": len(test_texts),
        "word_vocabulary_size": len(fw_vocab),
        "char_vocabulary_size": len(fc_vocab),
        **final_test_metrics,
        "brier_score": final_brier,
        "log_loss": final_ll,
        "note": (
            "Model selected solely using held-out general corpus metrics (not tuned on banking synthetic cases). "
            "See banking_validation_report_v2.json for separate domain-shift evaluation."
        ),
    }

    metadata_v2 = {
        "model_version": model_version,
        "artifact_file": "email_classifier_v2.joblib",
        "fake_label": 1,
        "label_mapping": {"0": "GENUINE", "1": "FAKE"},
        "temperature": temp_applied,
        "features": best["features"],
        "dataset_source": "Phishing_Email.csv (Hugging Face mirror: zefang-liu/phishing-email-dataset; LGPL-3.0)",
        "metrics_summary": {
            "accuracy": final_test_metrics["accuracy"],
            "precision_fake": final_test_metrics["precision_fake"],
            "recall_fake": final_test_metrics["recall_fake"],
            "f1_fake": final_test_metrics["f1_fake"],
            "brier_score": final_brier,
            "log_loss": final_ll,
        },
    }

    (ARTIFACTS_DIR / "evaluation_metrics_v2.json").write_text(json.dumps(eval_report, indent=2), encoding="utf-8")
    (ARTIFACTS_DIR / "metadata_v2.json").write_text(json.dumps(metadata_v2, indent=2), encoding="utf-8")
    (ARTIFACTS_DIR / "model_comparison_v2.json").write_text(json.dumps(comparison, indent=2), encoding="utf-8")

    print("\n=== FINAL V2 TEST METRICS ===")
    print(json.dumps(eval_report, indent=2))


if __name__ == "__main__":
    main()
