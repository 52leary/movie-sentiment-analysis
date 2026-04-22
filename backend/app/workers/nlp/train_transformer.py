from __future__ import annotations

import csv
from pathlib import Path

TRI_CLASS_LABELS = ("POSITIVE", "NEUTRAL", "NEGATIVE")


def read_training_rows(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            text = str(row.get("text", "")).strip()
            label = str(row.get("label", "")).strip().upper()
            if not text:
                continue
            if label not in TRI_CLASS_LABELS:
                raise ValueError(f"unknown label: {label}")
            rows.append({"text": text, "label": label})
    return rows


def main(dataset_path: str) -> None:
    path = Path(dataset_path)
    rows = read_training_rows(path)
    print(
        f"loaded {len(rows)} rows for offline transformer training "
        f"with labels={','.join(TRI_CLASS_LABELS)}"
    )


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m app.workers.nlp.train_transformer <dataset.csv>")
    main(sys.argv[1])
