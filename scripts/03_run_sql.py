"""Run a .sql file against the DuckDB database and print every named query.

Blocks are delimited by `-- @query: <name>`; see src/sql.py.

Run:
    .venv\\Scripts\\python.exe scripts\\03_run_sql.py sql/02_sales_kpis.sql
    .venv\\Scripts\\python.exe scripts\\03_run_sql.py sql/03_funnel.sql --to-csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import sql as sqllib  # noqa: E402
from src.load import DB_PATH, ROOT  # noqa: E402


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser()
    ap.add_argument("sql_file")
    ap.add_argument("--to-csv", action="store_true", help="also write results to reports/tables/")
    args = ap.parse_args()

    path = Path(args.sql_file)
    if not path.is_absolute():
        path = ROOT / path
    if not DB_PATH.exists():
        print(f"database missing: {DB_PATH}\nrun scripts/02_build_duckdb.py first")
        return 2

    queries = sqllib.parse_queries(path.read_text(encoding="utf-8"))
    if not queries:
        print("no '@query:' markers found")
        return 2

    con = duckdb.connect(str(DB_PATH), read_only=True)
    outdir = ROOT / "reports" / "tables"
    if args.to_csv:
        outdir.mkdir(parents=True, exist_ok=True)

    for name, stmt in queries:
        df = con.execute(stmt).df()
        print("=" * 100)
        print(f"# {name}  ({len(df)} rows, {len(df.columns)} cols)")
        print("=" * 100)
        with pd.option_context("display.width", 200, "display.max_columns", 50):
            print(df.to_string(index=False))
        print()
        if args.to_csv:
            target = outdir / f"{path.stem}__{name}.csv"
            df.to_csv(target, index=False, encoding="utf-8-sig")
            print(f"[csv] {target}")

    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
