"""Repeat purchase, cohort retention and repurchase intervals.

All customer-level work uses `customer_unique_id`. Using `customer_id` here is
the single most common way to get a 0% repeat rate on this dataset.
"""

from __future__ import annotations

import pandas as pd


def per_customer(orders: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
    """One row per real customer with their order count and first/last purchase."""
    df = orders.merge(
        customers[["customer_id", "customer_unique_id", "customer_state"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    return (
        df.groupby("customer_unique_id")
        .agg(
            orders=("order_id", "nunique"),
            first_ts=("purchase_ts", "min"),
            last_ts=("purchase_ts", "max"),
            state=("customer_state", "first"),
        )
        .reset_index()
    )


def repeat_summary(per_cust: pd.DataFrame, merged: pd.DataFrame) -> dict[str, float]:
    """Repeat rate and the share of GMV coming from customers with 2+ orders."""
    gmv_by_cust = merged.groupby("customer_unique_id")["price"].sum()
    repeat_ids = per_cust.loc[per_cust["orders"] >= 2, "customer_unique_id"]
    repeat_gmv = float(gmv_by_cust.reindex(repeat_ids).sum())
    total_gmv = float(gmv_by_cust.sum())
    buyers = len(per_cust)
    repeat = int((per_cust["orders"] >= 2).sum())
    three_plus = int((per_cust["orders"] >= 3).sum())
    return {
        "buyers": buyers,
        "repeat_buyers": repeat,
        "repeat_rate_pct": round(100 * repeat / buyers, 3),
        "buyers_3plus": three_plus,
        "rate_3plus_pct": round(100 * three_plus / buyers, 3),
        "repeat_gmv": round(repeat_gmv, 2),
        "repeat_gmv_share_pct": round(100 * repeat_gmv / total_gmv, 2),
        "orders_per_buyer": round(per_cust["orders"].mean(), 4),
        "max_orders_by_one_customer": int(per_cust["orders"].max()),
    }


def order_count_distribution(per_cust: pd.DataFrame) -> pd.DataFrame:
    out = per_cust["orders"].value_counts().sort_index().rename_axis("orders").reset_index(name="customers")
    out["pct"] = (100 * out["customers"] / out["customers"].sum()).round(3)
    out["cum_pct"] = out["pct"].cumsum().round(3)
    return out


def cohort_matrix(orders: pd.DataFrame, customers: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Customer counts and retention % by cohort (first purchase month) x month index.

    Right-censoring: a cohort formed in 2018-06 can only be observed for 3 months,
    so later columns are empty for late cohorts. The matrix keeps NaN there rather
    than 0 - 0 would read as "everyone churned", which is not what the data says.
    """
    df = orders.merge(
        customers[["customer_id", "customer_unique_id"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    first = df.groupby("customer_unique_id")["purchase_ts"].min().rename("first_ts")
    df = df.join(first, on="customer_unique_id")
    df["cohort"] = df["first_ts"].dt.to_period("M")
    df["month_index"] = (
        df["purchase_ts"].dt.to_period("M") - df["cohort"]
    ).apply(lambda x: x.n)

    counts = (
        df.groupby(["cohort", "month_index"])["customer_unique_id"]
        .nunique()
        .unstack(fill_value=0)
        .sort_index()
    )
    sizes = counts[0]
    retention = counts.div(sizes, axis=0) * 100
    # blank out cells beyond each cohort's observable horizon
    for i, cohort in enumerate(counts.index):
        horizon = (pd.Period("2018-08", "M") - cohort).n
        for col in counts.columns:
            if col > horizon:
                counts.loc[cohort, col] = 0
                retention.loc[cohort, col] = float("nan")
    counts.index = counts.index.astype(str)
    retention.index = retention.index.astype(str)
    return counts, retention.round(2)


def gap_stats(orders: pd.DataFrame, customers: pd.DataFrame) -> dict[str, float]:
    """Days between consecutive orders of the same customer (only repeat buyers).

    Gaps are measured between calendar dates, not raw timestamps: SQL uses
    date_diff('day', ...), which truncates, so a 30.4-day gap counts as 30. Using
    fractional days here would put boundary cases in a different bucket and make
    the "within 30 days" share differ by a tenth of a point.
    """
    df = orders.merge(
        customers[["customer_id", "customer_unique_id"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    ).sort_values(["customer_unique_id", "purchase_ts"])
    df["purchase_date"] = df["purchase_ts"].dt.normalize()
    df["prev_date"] = df.groupby("customer_unique_id")["purchase_date"].shift()
    gaps = (df["purchase_date"] - df["prev_date"]).dt.days
    gaps = gaps.dropna()
    return {
        "repeat_purchases": int(len(gaps)),
        "median_gap_days": round(float(gaps.median()), 1),
        "p25_gap_days": round(float(gaps.quantile(0.25)), 1),
        "p75_gap_days": round(float(gaps.quantile(0.75)), 1),
        "within_30d_pct": round(100 * float((gaps <= 30).mean()), 1),
        "within_90d_pct": round(100 * float((gaps <= 90).mean()), 1),
    }
