"""Batch 0 - dataset provenance and integrity check.

Purpose
-------
Before any analysis code is written, prove that the CSVs in data/raw/ are the
genuine Kaggle "Brazilian E-Commerce Public Dataset by Olist" and not a merged,
filtered or truncated re-upload.

Method
------
The Kaggle release has stable, well-known row counts and byte sizes. A mirror
that changes rows, drops columns or re-encodes the file will fail this check.
The script also fingerprints every file (sha256) so the exact snapshot used in
the report can be reproduced later.

Run
---
    .venv\\Scripts\\python.exe scripts\\00_verify_dataset.py
"""

from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

# Reference values from the official Kaggle release (v1, olistbr/brazilian-ecommerce).
# rows  = data rows excluding header
# bytes = exact file size of the Kaggle download, used as a second signal
EXPECTED: dict[str, dict[str, int]] = {
    "olist_customers_dataset.csv":            {"rows": 99_441,   "bytes": 9_033_957},
    "olist_geolocation_dataset.csv":          {"rows": 1_000_163, "bytes": 61_273_883},
    "olist_order_items_dataset.csv":          {"rows": 112_650,  "bytes": 15_438_671},
    "olist_order_payments_dataset.csv":       {"rows": 103_886,  "bytes": 5_777_138},
    "olist_order_reviews_dataset.csv":        {"rows": 99_224,   "bytes": 14_451_670},
    "olist_orders_dataset.csv":               {"rows": 99_441,   "bytes": 17_654_914},
    "olist_products_dataset.csv":             {"rows": 32_951,   "bytes": 2_379_446},
    "olist_sellers_dataset.csv":              {"rows": 3_095,    "bytes": 174_703},
    "product_category_name_translation.csv":  {"rows": 71,       "bytes": 2_613},
}


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def count_records(path: Path) -> tuple[int, int]:
    """Return (data_rows, raw_newlines) for a CSV file.

    Raw line counting is wrong for olist_order_reviews_dataset.csv: review
    comments contain embedded newlines inside quoted fields, so a byte-level
    line count over-reports by ~5.5k. csv.reader parses quotes correctly and
    gives the true record count.
    """
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        ncols = len(header)
        nrows = sum(1 for _ in reader)

    with path.open("rb") as fh:
        newlines = sum(block.count(b"\n") for block in iter(lambda: fh.read(1 << 20), b""))

    return nrows, newlines - 1  # minus header line


def main() -> int:
    if not RAW.is_dir():
        print(f"FATAL: missing directory {RAW}")
        return 2

    rows: list[dict[str, object]] = []
    failures: list[str] = []

    for name, exp in EXPECTED.items():
        path = RAW / name
        if not path.exists():
            failures.append(f"{name}: FILE MISSING")
            rows.append({"file": name, "status": "MISSING"})
            continue

        size = path.stat().st_size
        df = pd.read_csv(path, nrows=0)  # header only, cheap
        ncols = len(df.columns)

        nrows, raw_lines = count_records(path)
        embedded = max(0, raw_lines - nrows)

        row_ok = nrows == exp["rows"]
        size_ok = size == exp["bytes"]
        status = "OK" if (row_ok and size_ok) else "MISMATCH"
        if status != "OK":
            failures.append(
                f"{name}: rows {nrows} (exp {exp['rows']}), bytes {size} (exp {exp['bytes']})"
            )

        rows.append(
            {
                "file": name,
                "rows": nrows,
                "exp_rows": exp["rows"],
                "cols": ncols,
                "bytes": size,
                "exp_bytes": exp["bytes"],
                "emb_nl": embedded,
                "sha256": sha256(path)[:16],
                "status": status,
            }
        )

    table = pd.DataFrame(rows)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 50)

    print("=" * 78)
    print("OLIST DATASET INTEGRITY CHECK")
    print("=" * 78)
    print(table.to_string(index=False))
    print()

    # Column inventory is needed by batch 1 (data dictionary), so print it here.
    print("-" * 78)
    print("COLUMN INVENTORY")
    print("-" * 78)
    for name in EXPECTED:
        path = RAW / name
        if path.exists():
            cols = list(pd.read_csv(path, nrows=0).columns)
            print(f"\n{name} ({len(cols)} cols)")
            for c in cols:
                print(f"    - {c}")

    print()
    print("=" * 78)
    if failures:
        print(f"RESULT: FAIL ({len(failures)} problem(s))")
        for f in failures:
            print(f"  ! {f}")
        return 1

    total_rows = int(table["rows"].sum())
    total_mb = table["bytes"].sum() / 1e6
    print(f"RESULT: PASS - 9/9 files match Kaggle reference "
          f"({total_rows:,} rows, {total_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
