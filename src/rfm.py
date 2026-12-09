"""RFM segmentation on `customer_unique_id`.

Two honesty constraints shape this module:

1. F (frequency) is almost degenerate on this dataset: ~97% of buyers order once,
   so a 1-5 frequency score mostly measures noise. F is therefore reported as a
   flag (one-time vs repeat) and the segmentation uses R and M only. Pretending
   otherwise would produce five "segments" that differ by a handful of people.
2. Recency is measured against the last day of the analysis window (2018-08-31),
   not against today. Using today's date would label every customer "dormant".

Scores are quantile-based (qcut, 5 bins) rather than fixed thresholds, because
the dataset ships no business thresholds. Bin edges are returned so the report can
state exactly where each cut falls.
"""

from __future__ import annotations

import pandas as pd

REF_DATE = "2018-08-31"

# Segment order matters: the first matching rule wins.
SEGMENTS = [
    ("high_value_active", "高价值活跃"),
    ("new_potential", "新近潜力"),
    ("high_value_at_risk", "高价值流失风险"),
    ("core", "中坚客户"),
    ("low_value_dormant", "低价值沉睡"),
]


def customer_rfm(
    per_cust: pd.DataFrame, gmv_by_customer: pd.Series, ref_date: str = REF_DATE
) -> pd.DataFrame:
    """One row per customer with recency (days), frequency (orders) and monetary (GMV).

    Inputs come from the order-level customer table plus a GMV series keyed by
    `customer_unique_id`. Customers whose orders carry no line item get monetary
    = 0 instead of being dropped, so the RFM population matches the repeat-rate
    population (94,707 buyers), not the 94,703 with itemised orders.
    """
    ref = pd.Timestamp(ref_date)
    df = per_cust[["customer_unique_id", "orders", "last_ts"]].copy()
    df["monetary"] = df["customer_unique_id"].map(gmv_by_customer).fillna(0.0)
    df["frequency"] = df["orders"]
    df["recency_days"] = (ref - df["last_ts"].dt.normalize()).dt.days
    return df[["customer_unique_id", "recency_days", "frequency", "monetary"]]


def score_rfm(df: pd.DataFrame, q: int = 5) -> pd.DataFrame:
    """Add R_score (5 = most recent) and M_score (5 = highest spend) plus bin edges."""
    out = df.copy()

    r_bin = pd.qcut(out["recency_days"], q=q, labels=False, duplicates="drop")
    out["R_score"] = (r_bin.max() + 1 - r_bin).astype(int)  # low recency -> high score

    m_bin = pd.qcut(out["monetary"].rank(method="first"), q=q, labels=False, duplicates="drop")
    out["M_score"] = (m_bin + 1).astype(int)

    out.attrs["r_edges"] = list(pd.qcut(out["recency_days"], q=q, duplicates="drop").cat.categories)
    out.attrs["m_edges"] = list(
        pd.qcut(out["monetary"].rank(method="first"), q=q, duplicates="drop").cat.categories
    )
    return out


def assign_segment(df: pd.DataFrame) -> pd.DataFrame:
    """Map R/M scores onto five business-readable segments."""
    out = df.copy()
    r, m = out["R_score"], out["M_score"]

    out["segment"] = "low_value_dormant"
    out.loc[(r <= 2) & (m <= 2), "segment"] = "low_value_dormant"
    out.loc[(r == 3), "segment"] = "core"
    out.loc[(r >= 4) & (m < 4), "segment"] = "new_potential"
    out.loc[(r < 4) & (m >= 4), "segment"] = "high_value_at_risk"
    out.loc[(r >= 4) & (m >= 4), "segment"] = "high_value_active"

    label = dict(SEGMENTS)
    out["segment_label"] = out["segment"].map(label)
    return out


def segment_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Customer share, GMV share and repeat rate per segment."""
    total_cust = len(df)
    total_gmv = df["monetary"].sum()
    out = (
        df.groupby(["segment", "segment_label"])
        .agg(
            customers=("customer_unique_id", "nunique"),
            gmv=("monetary", "sum"),
            avg_monetary=("monetary", "mean"),
            med_recency_days=("recency_days", "median"),
            avg_orders=("frequency", "mean"),
        )
        .reset_index()
    )
    out["customer_share_pct"] = (100 * out["customers"] / total_cust).round(2)
    out["gmv_share_pct"] = (100 * out["gmv"] / total_gmv).round(2)
    out["avg_monetary"] = out["avg_monetary"].round(2)
    out["avg_orders"] = out["avg_orders"].round(3)
    out["med_recency_days"] = out["med_recency_days"].round(0)

    repeat = (
        df.assign(is_repeat=df["frequency"] >= 2)
        .groupby("segment")["is_repeat"]
        .mean()
        .mul(100)
        .round(2)
        .rename("repeat_rate_pct")
    )
    out = out.merge(repeat, on="segment")
    return out.sort_values("gmv", ascending=False).reset_index(drop=True)
