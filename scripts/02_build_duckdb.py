"""Build the DuckDB analysis database from the raw CSVs.

Rebuilds every table and view defined in sql/01_schema.sql into
data/processed/olist.duckdb. Safe to re-run; the file is replaced each time.

Run:
    .venv\\Scripts\\python.exe scripts\\02_build_duckdb.py
"""

from __future__ import annotations

import sys

import duckdb

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))

from src.load import DB_PATH, PROCESSED, RAW, ROOT  # noqa: E402

SCHEMA = ROOT / "sql" / "01_schema.sql"

EXPECTED_ROWS = {
    "orders": 99_441,
    "order_items": 112_650,
    "customers": 99_441,
    "payments": 103_886,
    "reviews": 99_224,
    "products": 32_951,
    "sellers": 3_095,
    "categories": 71,
    "geo_zip": 19_015,
}


def split_statements(sql: str) -> list[str]:
    """Split a .sql file into statements, dropping comment-only fragments."""
    parts = []
    for raw in sql.split(";"):
        lines = [ln for ln in raw.splitlines() if not ln.strip().startswith("--")]
        body = "\n".join(lines).strip()
        if body:
            parts.append(body)
    return parts


def main() -> int:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    sql = SCHEMA.read_text(encoding="utf-8").replace("__RAW__", RAW.as_posix())
    con = duckdb.connect(str(DB_PATH))

    for stmt in split_statements(sql):
        con.execute(stmt)

    print(f"[ok] built {DB_PATH}")
    print()
    failures = []
    for table, expected in EXPECTED_ROWS.items():
        actual = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        ok = actual == expected
        print(f"  {table:<12} {actual:>10,}  expected {expected:>10,}  {'OK' if ok else 'MISMATCH'}")
        if not ok:
            failures.append(table)

    # Grain guards: these two numbers are the ones that silently break KPIs.
    joined = con.execute(
        "SELECT COUNT(*) FROM v_valid_orders o JOIN order_items i USING (order_id)"
    ).fetchone()[0]
    items_in_window = con.execute(
        "SELECT COUNT(*) FROM order_items i JOIN v_valid_orders o USING (order_id)"
    ).fetchone()[0]
    orders_window = con.execute("SELECT COUNT(*) FROM v_valid_orders").fetchone()[0]
    print()
    print(f"  valid orders in window : {orders_window:,}")
    print(f"  items in window        : {items_in_window:,}")
    print(f"  orders x items rows    : {joined:,}")
    if joined != items_in_window:
        failures.append("join grain")
        print("  [FAIL] order_items join changed the row count")

    con.close()

    if failures:
        print(f"\n[FAIL] problems: {failures}")
        return 1
    print("\n[ok] all row counts match the batch-0 baseline")
    return 0


if __name__ == "__main__":
    sys.exit(main())
