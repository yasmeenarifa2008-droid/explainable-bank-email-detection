"""Reproducible preprocessing pipeline for email phishing detection.

Reads raw CSV datasets from datasets/raw/, cleans text, maps labels
consistently (FAKE=1, GENUINE=0), deduplicates before splitting to prevent
train/test leakage, and writes stratified splits to datasets/processed/.

Uses pure pandas + numpy so it runs cleanly even where compiled scikit-learn
extensions are restricted by host policy. Original files inside datasets/raw/
are never modified.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "datasets" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "datasets" / "processed"

TEXT_COLUMN_CANDIDATES = (
    "Email Text",
    "email_text",
    "text",
    "text_combined",
    "body",
    "message",
    "email",
    "content",
)
LABEL_COLUMN_CANDIDATES = (
    "Email Type",
    "email_type",
    "label",
    "class",
    "category",
    "target",
)

FAKE_LABELS = {"phishing email", "phishing", "spam", "fake", "fraud", "malicious", "1", "true"}
GENUINE_LABELS = {"safe email", "safe", "ham", "legitimate", "genuine", "benign", "normal", "0", "false"}

MIN_TEXT_LENGTH = 10
WHITESPACE_RE = re.compile(r"\s+")


def normalize_text(value: object) -> str:
    """Convert raw text to clean single-spaced plain string."""
    if pd.isna(value):
        return ""
    text = str(value).replace("\x00", " ").strip()
    return WHITESPACE_RE.sub(" ", text)


def text_fingerprint(text: str) -> str:
    """Case-insensitive whitespace-normalized SHA-256 fingerprint for deduplication."""
    return hashlib.sha256(text.lower().encode("utf-8", errors="ignore")).hexdigest()


def map_label(value: object) -> tuple[str, int] | None:
    """Map heterogeneous raw labels to ('FAKE', 1) or ('GENUINE', 0)."""
    if pd.isna(value):
        return None
    cleaned = str(value).strip().lower()
    if cleaned in FAKE_LABELS:
        return ("FAKE", 1)
    if cleaned in GENUINE_LABELS:
        return ("GENUINE", 0)
    return None


def detect_column(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    lower_map = {col.strip().lower(): col for col in columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def find_raw_csv(raw_dir: Path = RAW_DIR) -> Path:
    preferred = raw_dir / "Phishing_Email.csv"
    if preferred.exists():
        return preferred
    csv_files = sorted(raw_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(
            f"No CSV dataset found in {raw_dir}. Place a raw email phishing CSV there first."
        )
    return csv_files[0]


def stratified_split(
    df: pd.DataFrame,
    label_col: str = "label",
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Deterministic stratified train/test split using numpy Generator."""
    rng = np.random.default_rng(random_state)
    train_indices: list[int] = []
    test_indices: list[int] = []

    for _, group in df.groupby(label_col, sort=True):
        idx = group.index.to_numpy(copy=True)
        rng.shuffle(idx)
        n_test = max(1, int(round(len(idx) * test_size)))
        test_indices.extend(idx[:n_test].tolist())
        train_indices.extend(idx[n_test:].tolist())

    rng.shuffle(train_indices)
    rng.shuffle(test_indices)
    return df.loc[train_indices].reset_index(drop=True), df.loc[test_indices].reset_index(drop=True)


def preprocess_dataset(
    raw_csv_path: Path | None = None,
    processed_dir: Path = PROCESSED_DIR,
    test_size: float = 0.2,
    random_state: int = 42,
) -> dict:
    """Execute end-to-end cleaning, deduplication, and stratified train/test splitting."""
    csv_path = raw_csv_path or find_raw_csv()
    processed_dir.mkdir(parents=True, exist_ok=True)

    df_raw = pd.read_csv(csv_path, encoding="utf-8", low_memory=False)
    total_raw = len(df_raw)

    text_col = detect_column(list(df_raw.columns), TEXT_COLUMN_CANDIDATES)
    label_col = detect_column(list(df_raw.columns), LABEL_COLUMN_CANDIDATES)
    if text_col is None or label_col is None:
        raise ValueError(
            f"Could not detect text/label columns in {list(df_raw.columns)}. "
            f"Detected text={text_col!r}, label={label_col!r}."
        )

    df = pd.DataFrame(
        {
            "text": df_raw[text_col].map(normalize_text),
            "raw_label": df_raw[label_col],
        }
    )

    missing_or_empty_mask = df["text"].str.len() == 0
    dropped_empty = int(missing_or_empty_mask.sum())
    df = df.loc[~missing_or_empty_mask].copy()

    short_mask = df["text"].str.len() < MIN_TEXT_LENGTH
    dropped_short = int(short_mask.sum())
    df = df.loc[~short_mask].copy()

    mapped = df["raw_label"].map(map_label)
    invalid_label_mask = mapped.isna()
    dropped_invalid_labels = int(invalid_label_mask.sum())
    df = df.loc[~invalid_label_mask].copy()
    mapped = mapped.loc[df.index]

    df["label_name"] = mapped.map(lambda x: x[0])
    df["label"] = mapped.map(lambda x: x[1]).astype(int)

    # Deduplicate BEFORE splitting using normalized text fingerprint to stop leakage
    df["fingerprint"] = df["text"].map(text_fingerprint)
    before_dedup = len(df)

    # Remove ambiguous emails that appear with conflicting labels
    label_counts = df.groupby("fingerprint")["label"].nunique()
    conflicting_fps = set(label_counts[label_counts > 1].index)
    dropped_conflicting = int(df["fingerprint"].isin(conflicting_fps).sum())
    if conflicting_fps:
        df = df.loc[~df["fingerprint"].isin(conflicting_fps)].copy()

    before_exact_dedup = len(df)
    df = df.drop_duplicates(subset=["fingerprint"], keep="first").reset_index(drop=True)
    dropped_duplicates = before_exact_dedup - len(df)

    train_df, test_df = stratified_split(
        df[["text", "label", "label_name", "fingerprint"]],
        label_col="label",
        test_size=test_size,
        random_state=random_state,
    )

    # Assert zero duplicate leakage across train and test
    leak_count = len(set(train_df["fingerprint"]).intersection(set(test_df["fingerprint"])))
    assert leak_count == 0, f"Detected {leak_count} duplicate emails leaking across train/test!"

    train_out = processed_dir / "train.csv"
    test_out = processed_dir / "test.csv"
    full_out = processed_dir / "cleaned_emails.csv"

    df[["text", "label", "label_name"]].to_csv(full_out, index=False, encoding="utf-8")
    train_df[["text", "label", "label_name"]].to_csv(train_out, index=False, encoding="utf-8")
    test_df[["text", "label", "label_name"]].to_csv(test_out, index=False, encoding="utf-8")

    summary = {
        "raw_file": str(csv_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "source_columns_detected": {"text": text_col, "label": label_col},
        "total_raw_records": total_raw,
        "dropped_empty_or_null": dropped_empty,
        "dropped_too_short_lt_10_chars": dropped_short,
        "dropped_invalid_labels": dropped_invalid_labels,
        "dropped_conflicting_duplicate_records": dropped_conflicting,
        "dropped_exact_duplicates": dropped_duplicates,
        "records_before_dedup": before_dedup,
        "final_clean_records": int(len(df)),
        "class_distribution": {
            "GENUINE": int((df["label"] == 0).sum()),
            "FAKE": int((df["label"] == 1).sum()),
        },
        "train_records": int(len(train_df)),
        "test_records": int(len(test_df)),
        "train_class_distribution": {
            "GENUINE": int((train_df["label"] == 0).sum()),
            "FAKE": int((train_df["label"] == 1).sum()),
        },
        "test_class_distribution": {
            "GENUINE": int((test_df["label"] == 0).sum()),
            "FAKE": int((test_df["label"] == 1).sum()),
        },
        "train_test_duplicate_leak_count": leak_count,
        "split_strategy": f"stratified {int((1-test_size)*100)}/{int(test_size*100)}",
        "random_state": random_state,
        "outputs": {
            "cleaned_emails": str(full_out.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            "train": str(train_out.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            "test": str(test_out.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        },
    }

    summary_path = processed_dir / "preprocessing_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    result = preprocess_dataset()
    print(json.dumps(result, indent=2))
