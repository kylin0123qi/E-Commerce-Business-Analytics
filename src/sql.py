"""Tiny SQL-file runner shared by the CLI script and the reconciliation test.

A single .sql file can hold a whole topic; blocks are separated by
`-- @query: <name>` markers so each one can be executed and inspected on its own.
"""

from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pandas as pd

MARKER = re.compile(r"^--\s*@query:\s*(\S+)\s*$", re.MULTILINE)


def parse_queries(sql_text: str) -> list[tuple[str, str]]:
    """Return [(name, statement)] in file order."""
    matches = list(MARKER.finditer(sql_text))
    out: list[tuple[str, str]] = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(sql_text)
        lines = [ln for ln in sql_text[start:end].splitlines() if not ln.strip().startswith("--")]
        stmt = "\n".join(lines).strip().rstrip(";")
        if stmt:
            out.append((m.group(1), stmt))
    return out


def load_queries(path: Path) -> dict[str, str]:
    return dict(parse_queries(path.read_text(encoding="utf-8")))


def run(con: duckdb.DuckDBPyConnection, path: Path, name: str) -> pd.DataFrame:
    return con.execute(load_queries(path)[name]).df()
