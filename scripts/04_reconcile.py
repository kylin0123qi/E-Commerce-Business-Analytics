"""Reconciliation test: pandas and SQL must produce identical numbers.

This is the guard against "two implementations, two different truths". It runs
the queries in sql/02_sales_kpis.sql and sql/03_funnel.sql, runs the independent
pandas implementations in src/kpi.py and src/funnel.py, and fails loudly if any
shared metric differs.

Run:
    .venv\\Scripts\\python.exe scripts\\04_reconcile.py
Exit code 0 = all checks pass.
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import funnel, kpi, load, retention, rfm  # noqa: E402
from src import sql as sqllib  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SQL_KPI = ROOT / "sql" / "02_sales_kpis.sql"
SQL_FUNNEL = ROOT / "sql" / "03_funnel.sql"
SQL_RET = ROOT / "sql" / "04_retention_rfm.sql"

RTOL = 1e-3
ATOL = 0.01


def compare(
    label: str,
    sql_df: pd.DataFrame,
    pd_df: pd.DataFrame,
    key: str | None,
    cols: list[str],
) -> dict[str, object]:
    """Compare selected columns, aligning on `key` when given."""
    s, p = sql_df.copy(), pd_df.copy()
    if key is not None:
        s[key] = s[key].astype(str)
        p[key] = p[key].astype(str)
        both = s[[key]].merge(p[[key]], on=key)
        s = s.set_index(key).loc[both[key]].reset_index()
        p = p.set_index(key).loc[both[key]].reset_index()

    problems = []
    max_diff = 0.0
    for col in cols:
        if col not in s.columns or col not in p.columns:
            problems.append(f"{col}: missing column")
            continue
        a = pd.to_numeric(s[col], errors="coerce").to_numpy(dtype=float)
        b = pd.to_numeric(p[col], errors="coerce").to_numpy(dtype=float)
        if len(a) != len(b):
            problems.append(f"{col}: length {len(a)} vs {len(b)}")
            continue
        both_nan = np.isnan(a) & np.isnan(b)
        diff = np.where(both_nan, 0.0, np.abs(a - b))
        diff = np.nan_to_num(diff, nan=np.inf)
        max_diff = max(max_diff, float(diff.max()) if diff.size else 0.0)
        bad = ~both_nan & ~np.isclose(a, b, rtol=RTOL, atol=ATOL, equal_nan=True)
        if bad.any():
            idx = int(np.argmax(bad))
            problems.append(f"{col}: {int(bad.sum())} mismatch(es), e.g. {a[idx]} vs {b[idx]}")

    return {
        "check": label,
        "rows_compared": len(s),
        "max_abs_diff": round(max_diff, 6),
        "status": "PASS" if not problems else "FAIL",
        "detail": "; ".join(problems),
    }


def main() -> int:
    if not load.DB_PATH.exists():
        print(f"database missing: {load.DB_PATH}\nrun scripts/02_build_duckdb.py first")
        return 2

    frames = load.load_all()
    orders = frames["orders"]
    customers = frames["customers"]
    merged = load.joined_orders_items(orders, frames["items"], customers)
    con = duckdb.connect(str(load.DB_PATH), read_only=True)

    results = []

    # 1. window totals
    sql_totals = sqllib.run(con, SQL_KPI, "window_totals").iloc[0].to_dict()
    py_totals = kpi.total_kpis(merged)
    results.append(
        compare(
            "window_totals",
            pd.DataFrame([sql_totals]),
            pd.DataFrame([py_totals]),
            None,
            ["orders", "buyers", "items", "gmv", "freight", "aov",
             "units_per_order", "avg_unit_price", "freight_ratio_pct"],
        )
    )

    # 2. monthly KPIs
    results.append(
        compare(
            "monthly_kpis",
            sqllib.run(con, SQL_KPI, "monthly_kpis"),
            kpi.monthly_kpis(merged),
            "month",
            ["orders", "buyers", "items", "gmv", "freight", "aov",
             "units_per_order", "avg_unit_price", "freight_ratio_pct",
             "gmv_mom_pct", "orders_mom_pct", "aov_mom_pct"],
        )
    )

    # 3. status mix (window, all statuses)
    results.append(
        compare(
            "status_mix",
            sqllib.run(con, SQL_KPI, "status_mix"),
            kpi.status_mix(orders),
            "status",
            ["orders", "pct"],
        )
    )

    # 4. category KPIs
    results.append(
        compare(
            "category_kpis",
            sqllib.run(con, SQL_KPI, "category_kpis"),
            kpi.category_kpis(merged, frames["products"], frames["categories"]),
            "category",
            ["orders", "items", "gmv", "aov", "share_pct"],
        )
    )

    # 5. funnel stages
    results.append(
        compare(
            "funnel_stages",
            sqllib.run(con, SQL_FUNNEL, "funnel_stages"),
            funnel.funnel_counts(load.valid_window_orders(orders)),
            "stage",
            ["orders", "pct_of_placed", "median_days_since_purchase"],
        )
    )

    # 6. stage durations
    results.append(
        compare(
            "stage_durations",
            sqllib.run(con, SQL_FUNNEL, "stage_durations"),
            funnel.stage_durations(load.valid_window_orders(orders)),
            "leg",
            ["n", "median_days", "p90_days", "max_days"],
        )
    )

    # 7. monthly completion
    results.append(
        compare(
            "monthly_completion",
            sqllib.run(con, SQL_FUNNEL, "monthly_completion"),
            funnel.monthly_completion(orders),
            "month",
            ["placed", "paid", "shipped", "delivered", "delivered_pct",
             "median_delivery_days", "late_orders", "late_pct_of_delivered"],
        )
    )

    # ------------------------------------------------------------------
    # Batch 3: retention, RFM base and delivery experience
    # ------------------------------------------------------------------
    valid = load.valid_window_orders(orders)
    per_cust = retention.per_customer(valid, customers)
    gmv_by_customer = merged.groupby("customer_unique_id")["price"].sum()
    rep = retention.repeat_summary(per_cust, merged)

    # 8. repeat rate
    results.append(
        compare(
            "repeat_rate",
            sqllib.run(con, SQL_RET, "repeat_rate"),
            pd.DataFrame([rep]),
            None,
            ["buyers", "repeat_buyers", "repeat_rate_pct", "buyers_3plus",
             "rate_3plus_pct", "repeat_gmv", "repeat_gmv_share_pct"],
        )
    )

    # 9. cohort retention (long form: cohort x month_index)
    counts, _ = retention.cohort_matrix(valid, customers)
    long = (
        counts.stack()
        .rename("customers")
        .reset_index()
        .rename(columns={"level_0": "cohort", "level_1": "month_index"})
    )
    long["key"] = long["cohort"].astype(str) + "|" + long["month_index"].astype(str)
    sql_cohort = sqllib.run(con, SQL_RET, "cohort_retention")
    sql_cohort["key"] = sql_cohort["cohort"] + "|" + sql_cohort["month_index"].astype(str)
    results.append(
        compare("cohort_retention", sql_cohort, long, "key", ["customers"])
    )

    # 10. repurchase interval
    gaps = retention.gap_stats(valid, customers)
    results.append(
        compare(
            "repurchase_interval",
            sqllib.run(con, SQL_RET, "repurchase_interval"),
            pd.DataFrame([gaps]),
            None,
            ["repeat_purchases", "median_gap_days", "p25_gap_days", "p75_gap_days",
             "within_30d_pct", "within_90d_pct"],
        )
    )

    # 11. RFM base statistics
    rfm_df = rfm.customer_rfm(per_cust, gmv_by_customer)
    rfm_stats = pd.DataFrame(
        [{
            "customers": len(rfm_df),
            "avg_recency_days": round(rfm_df["recency_days"].mean(), 2),
            "med_recency_days": round(rfm_df["recency_days"].median(), 2),
            "avg_frequency": round(rfm_df["frequency"].mean(), 4),
            "med_frequency": round(float(rfm_df["frequency"].median()), 2),
            "avg_monetary": round(rfm_df["monetary"].mean(), 2),
            "med_monetary": round(rfm_df["monetary"].median(), 2),
            "total_gmv": round(rfm_df["monetary"].sum(), 2),
        }]
    )
    results.append(
        compare(
            "rfm_base",
            sqllib.run(con, SQL_RET, "rfm_base"),
            rfm_stats,
            None,
            ["customers", "avg_recency_days", "med_recency_days", "avg_frequency",
             "med_frequency", "avg_monetary", "med_monetary", "total_gmv"],
        )
    )

    # 12. late delivery by state
    results.append(
        compare(
            "late_by_state",
            sqllib.run(con, SQL_RET, "late_by_state"),
            funnel.late_by_state(valid, customers),
            "customer_state",
            ["delivered_orders", "late_orders", "late_pct", "median_delivery_days"],
        )
    )

    # 13. review score: late vs on time
    results.append(
        compare(
            "review_vs_delivery",
            sqllib.run(con, SQL_RET, "review_vs_delivery"),
            funnel.review_vs_delivery(valid, frames["reviews"]),
            "delivery_group",
            ["orders", "avg_review_score", "bad_review_pct", "five_star_pct"],
        )
    )

    con.close()

    out = pd.DataFrame(results)
    with pd.option_context("display.width", 200, "display.max_colwidth", 80):
        print(out.to_string(index=False))

    report = ROOT / "reports" / "02_reconciliation.md"
    report.write_text(
        "# pandas / SQL reconciliation\n\n"
        "Generated by `scripts/04_reconcile.py`. Each row compares one metric group "
        "computed twice: once in DuckDB SQL (`sql/`), once in pandas (`src/`). "
        f"Tolerance: rtol={RTOL}, atol={ATOL}.\n\n"
        + out.to_markdown(index=False)
        + "\n",
        encoding="utf-8",
    )
    print(f"\n[saved] {report}")

    failed = out[out["status"] != "PASS"]
    if len(failed):
        print(f"\n[FAIL] {len(failed)} check(s) disagree between pandas and SQL")
        return 1

    print(f"\n[ok] {len(out)}/{len(out)} checks agree between pandas and SQL")
    return 0


if __name__ == "__main__":
    sys.exit(main())

