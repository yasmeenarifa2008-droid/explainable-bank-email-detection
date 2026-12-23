"""Baseline TF-IDF + L2 Logistic Regression trainer for fake/phishing email detection.

Implementation note:
Uses NumPy + SciPy (scipy.sparse + scipy.optimize.minimize with L-BFGS-B) to train
the exact same mathematical model as scikit-learn's TfidfVectorizer (1-2 ngrams,
sublinear TF, smooth IDF, L2 row norm) + balanced L2 LogisticRegression.
This avoids host Application Control blocks on compiled scikit-learn .pyd files
on this Windows Python 3.14 environment while saving a portable joblib artifact:
  - ml/artifacts/email_classifier.joblib
  - ml/artifacts/metadata.json
  - ml/artifacts/evaluation_metrics.json
  - ml/artifacts/top_features.json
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
from scipy.optimize import minimize

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "datasets" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "ml" / "artifacts"

MODEL_VERSION = "tfidf-logreg-baseline-v1"
TOKEN_RE = re.compile(r"(?u)\b[a-zA-Z][a-zA-Z0-9_]+\b")

MAX_FEATURES = 25000
MIN_DF = 2
REG_C = 1.5

ENGLISH_STOP_WORDS: frozenset[str] = frozenset(
    {
        "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
        "any", "are", "as", "at", "be", "because", "been", "before", "being", "below",
        "between", "both", "but", "by", "can", "could", "did", "do", "does", "doing",
        "down", "during", "each", "few", "for", "from", "further", "had", "has", "have",
        "having", "he", "her", "here", "hers", "herself", "him", "himself", "his", "how",
        "if", "in", "into", "is", "it", "its", "itself", "just", "me", "more", "most",
        "my", "myself", "no", "nor", "not", "now", "of", "off", "on", "once", "only",
        "or", "other", "our", "ours", "ourselves", "out", "over", "own", "same", "she",
        "should", "so", "some", "such", "than", "that", "the", "their", "theirs", "them",
        "themselves", "then", "there", "these", "they", "this", "those", "through", "to",
        "too", "under", "until", "up", "very", "was", "we", "were", "what", "when",
        "where", "which", "while", "who", "whom", "why", "will", "with", "would", "you",
        "your", "yours", "yourself", "yourselves",
    }
)


def tokenize_ngrams(text: str, stop_words: frozenset[str] = ENGLISH_STOP_WORDS) -> list[str]:
    """Lowercase tokenization with stopword removal and 1-2 word n-grams."""
    tokens = [tok.lower() for tok in TOKEN_RE.findall(text)]
    filtered = [tok for tok in tokens if tok not in stop_words and len(tok) <= 40]
    bigrams = [f"{filtered[i]} {filtered[i + 1]}" for i in range(len(filtered) - 1)]
    return filtered + bigrams


def fit_tfidf(texts: list[str]) -> tuple[dict[str, int], np.ndarray, sparse.csr_matrix]:
    """Fit TF-IDF vocabulary & smooth IDF and return L2-normalized sparse CSR matrix."""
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

    # Keep terms meeting min_df, capped to top MAX_FEATURES by total term frequency
    eligible = [(term, tf_counts_all[term]) for term, df in df_counts.items() if df >= MIN_DF]
    eligible.sort(key=lambda item: (-item[1], item[0]))
    top_terms = eligible[:MAX_FEATURES]

    vocab = {term: idx for idx, (term, _) in enumerate(top_terms)}
    n_features = len(vocab)
    idf = np.empty(n_features, dtype=np.float64)
    for term, idx in vocab.items():
        # Smooth IDF matching scikit-learn default: log((1 + n) / (1 + df)) + 1
        idf[idx] = math.log((1.0 + n_docs) / (1.0 + df_counts[term])) + 1.0

    X = build_tfidf_matrix(doc_counters, vocab, idf)
    return vocab, idf, X


def build_tfidf_matrix(
    doc_counters: list[Counter[str]],
    vocab: dict[str, int],
    idf: np.ndarray,
) -> sparse.csr_matrix:
    rows: list[int] = []
    cols: list[int] = []
    data: list[float] = []

    for row_idx, counts in enumerate(doc_counters):
        row_cols: list[int] = []
        row_vals: list[float] = []
        for term, cnt in counts.items():
            col_idx = vocab.get(term)
            if col_idx is not None:
                tf = 1.0 + math.log(cnt)  # sublinear_tf=True
                row_cols.append(col_idx)
                row_vals.append(tf * idf[col_idx])
        if row_vals:
            norm = math.sqrt(sum(v * v for v in row_vals)) or 1.0
            rows.extend([row_idx] * len(row_cols))
            cols.extend(row_cols)
            data.extend([v / norm for v in row_vals])

    return sparse.csr_matrix(
        (np.asarray(data, dtype=np.float64), (np.asarray(rows, dtype=np.int32), np.asarray(cols, dtype=np.int32))),
        shape=(len(doc_counters), len(vocab)),
        dtype=np.float64,
    )


def transform_tfidf(
    texts: list[str],
    vocab: dict[str, int],
    idf: np.ndarray,
    stop_words: frozenset[str] = ENGLISH_STOP_WORDS,
) -> sparse.csr_matrix:
    doc_counters = [Counter(tokenize_ngrams(t, stop_words)) for t in texts]
    return build_tfidf_matrix(doc_counters, vocab, idf)


def sigmoid(z: np.ndarray) -> np.ndarray:
    return np.where(z >= 0, 1.0 / (1.0 + np.exp(-z)), np.exp(z) / (1.0 + np.exp(z)))


def fit_logistic_regression(
    X: sparse.csr_matrix,
    y: np.ndarray,
    C: float = REG_C,
    max_iter: int = 200,
) -> tuple[np.ndarray, float]:
    """Fit class-balanced L2-regularized Logistic Regression via L-BFGS-B."""
    n_samples, n_features = X.shape
    n_pos = float(np.sum(y == 1))
    n_neg = float(np.sum(y == 0))
    w_pos = n_samples / (2.0 * max(1.0, n_pos))
    w_neg = n_samples / (2.0 * max(1.0, n_neg))
    sample_weights = np.where(y == 1, w_pos, w_neg)
    lam = 1.0 / C

    def loss_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
        w = params[:n_features]
        b = params[n_features]
        z = X.dot(w) + b
        # Numerically stable binary cross-entropy: log(1 + exp(z)) - y * z
        bce = np.logaddexp(0.0, z) - y * z
        loss = float(np.dot(sample_weights, bce) + 0.5 * lam * np.dot(w, w))

        p = sigmoid(z)
        diff = sample_weights * (p - y)
        grad_w = X.T.dot(diff) + lam * w
        grad_b = float(np.sum(diff))
        grad = np.empty(n_features + 1, dtype=np.float64)
        grad[:n_features] = grad_w
        grad[n_features] = grad_b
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


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    total = max(1, tn + fp + fn + tp)

    accuracy = (tp + tn) / total
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "accuracy": round(float(accuracy), 4),
        "precision_fake": round(float(precision), 4),
        "recall_fake": round(float(recall), 4),
        "f1_fake": round(float(f1), 4),
        "confusion_matrix": {
            "labels": ["GENUINE (0)", "FAKE (1)"],
            "matrix": [[tn, fp], [fn, tp]],
            "tn_genuine_correct": tn,
            "fp_genuine_as_fake": fp,
            "fn_fake_as_genuine": fn,
            "tp_fake_correct": tp,
        },
    }


def train_and_evaluate(
    processed_dir: Path = PROCESSED_DIR,
    artifacts_dir: Path = ARTIFACTS_DIR,
) -> dict:
    train_path = processed_dir / "train.csv"
    test_path = processed_dir / "test.csv"
    if not train_path.exists() or not test_path.exists():
        raise FileNotFoundError(
            "Processed train/test splits not found. Run 'python ml/preprocess.py' first."
        )

    train_df = pd.read_csv(train_path, encoding="utf-8").dropna(subset=["text", "label"]).copy()
    test_df = pd.read_csv(test_path, encoding="utf-8").dropna(subset=["text", "label"]).copy()

    X_train_texts = train_df["text"].astype(str).tolist()
    y_train = train_df["label"].astype(int).to_numpy()
    X_test_texts = test_df["text"].astype(str).tolist()
    y_test = test_df["label"].astype(int).to_numpy()

    vocab, idf, X_train = fit_tfidf(X_train_texts)
    X_test = transform_tfidf(X_test_texts, vocab, idf)

    coef, intercept = fit_logistic_regression(X_train, y_train, C=REG_C)
    test_probs = sigmoid(X_test.dot(coef) + intercept)
    y_pred = (test_probs >= 0.5).astype(int)

    score_metrics = compute_metrics(y_test, y_pred)

    metrics = {
        "model_version": MODEL_VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": "TF-IDF Vectorizer (1-2 ngrams, max 25000, sublinear_tf) + Balanced L2 Logistic Regression (scipy L-BFGS-B)",
        "runtime_note": (
            "Trained with NumPy/SciPy L-BFGS-B because Windows Application Control blocked "
            "compiled scikit-learn 1.10.0 .pyd files on this host."
        ),
        "train_samples": int(len(X_train_texts)),
        "test_samples": int(len(X_test_texts)),
        "vocabulary_size": int(len(vocab)),
        **score_metrics,
        "note": (
            "Baseline model evaluated on held-out deduplicated email corpus split. "
            "Not a claim of production-grade bank-specific accuracy."
        ),
    }

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    model_path = artifacts_dir / "email_classifier.joblib"
    metadata_path = artifacts_dir / "metadata.json"
    metrics_path = artifacts_dir / "evaluation_metrics.json"

    # Portable dict artifact (no custom pickled classes, unpickles cleanly anywhere)
    artifact = {
        "model_type": "tfidf_logreg_scipy_lbfgs",
        "model_version": MODEL_VERSION,
        "classes": [0, 1],
        "label_mapping": {"0": "GENUINE", "1": "FAKE"},
        "vocabulary": vocab,
        "idf": idf,
        "coef": coef,
        "intercept": intercept,
        "stop_words": sorted(ENGLISH_STOP_WORDS),
        "ngram_range": [1, 2],
        "sublinear_tf": True,
        "min_df": MIN_DF,
        "reg_c": REG_C,
    }
    joblib.dump(artifact, model_path, compress=3)

    metadata = {
        "model_version": MODEL_VERSION,
        "model_type": "tfidf_logreg_scipy_lbfgs",
        "artifact_file": "email_classifier.joblib",
        "fake_label": 1,
        "label_mapping": {"0": "GENUINE", "1": "FAKE"},
        "input_format": "subject + '\\n' + body + optional '\\n' + sender",
        "dataset_source": "Phishing_Email.csv (Hugging Face mirror: zefang-liu/phishing-email-dataset; LGPL-3.0)",
        "metrics_summary": {
            "accuracy": metrics["accuracy"],
            "precision_fake": metrics["precision_fake"],
            "recall_fake": metrics["recall_fake"],
            "f1_fake": metrics["f1_fake"],
        },
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    # Export top global features
    inv_vocab = {idx: term for term, idx in vocab.items()}
    top_fake_idx = np.argsort(coef)[-15:][::-1]
    top_genuine_idx = np.argsort(coef)[:15]
    top_features = {
        "top_fake_terms": [
            {"term": inv_vocab[int(i)], "coef": round(float(coef[i]), 4)}
            for i in top_fake_idx
        ],
        "top_genuine_terms": [
            {"term": inv_vocab[int(i)], "coef": round(float(coef[i]), 4)}
            for i in top_genuine_idx
        ],
    }
    (artifacts_dir / "top_features.json").write_text(
        json.dumps(top_features, indent=2), encoding="utf-8"
    )

    return metrics


if __name__ == "__main__":
    results = train_and_evaluate()
    print(json.dumps(results, indent=2))
