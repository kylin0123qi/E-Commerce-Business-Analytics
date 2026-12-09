"""Order fulfilment funnel (pandas implementation).

Olist has no page-view, cart or checkout events. The only observable stages are
timestamps on the order itself, so this is a *fulfilment* funnel:

    下单 (valid order) -> 支付成功 (approved_ts) -> 发货 (carrier_ts) -> 妥投 (delivered_ts)

It answers "where do orders stall or die after placement", not "why do visitors
not convert". The report must label it this way; calling it a conversion funnel
would be fabricating data the dataset does not contain.
"""

from __future__ import annotations

import pandas as pd

# (stage key, column that must be non-null to reach the stage). Keys match the
# `stage` values returned by sql/03_funnel.sql so the two can be reconciled.
STAGES = [
    ("placed", None),
    ("paid", "approved_ts"),
    ("shipped", "carrier_ts"),
    ("delivered", "delivered_ts"),
]


def funnel_counts(orders: pd.DataFrame, month: str | None = None) -> pd.DataFrame:
    """Stage populations, conversion rates and median elapsed days since purchase."""
    df = orders
    if month is not None:
        df = df[df["month"] == month]

    base = len(df)
    rows = []
    for name, col in STAGES:
        if col is None:
            reached = df
        else:
            reached = df[df[col].notna()]

        if col is None:
            # No elapsed time at the entry stage; NULL is the honest value.
            median_days = None
            p90_days = None
        else:
            elapsed = (reached[col] - reached["purchase_ts"]).dt.total_seconds() / 86400
            median_days = round(float(elapsed.median()), 2) if len(reached) else None
            p90_days = round(float(elapsed.quantile(0.9)), 2) if len(reached) else None

        rows.append(
            {
                "stage": name,
                "orders": len(reached),
                "pct_of_placed": round(100 * len(reached) / base, 3) if base else 0.0,
                "drop_from_prev": None if not rows else rows[-1]["orders"] - len(reached),
                "median_days_since_purchase": median_days,
                "p90_days_since_purchase": p90_days,
            }
        )

    return pd.DataFrame(rows)


def monthly_completion(orders: pd.DataFrame) -> pd.DataFrame:
    """Per month: placed / paid / shipped / delivered, plus delivered share and median lead time."""
    win = orders[orders["is_valid"]]
    g = win.groupby("month")
    out = pd.DataFrame(
        {
            "placed": g["order_id"].size(),
            "paid": g["approved_ts"].count(),
            "shipped": g["carrier_ts"].count(),
            "delivered": g["delivered_ts"].count(),
            "median_delivery_days": g["delivery_days"].median(),
            "late_orders": g["late"].sum(),
        }
    ).sort_index()
    out["delivered_pct"] = (100 * out["delivered"] / out["placed"]).round(3)
    out["late_pct_of_delivered"] = (100 * out["late_orders"] / out["delivered"]).round(3)
    out["median_delivery_days"] = out["median_delivery_days"].round(2)
    return out.reset_index()


def late_by_state(orders: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
    """Late-delivery rate by customer state, on delivered orders only."""
    df = orders[orders["is_valid"] & orders["delivered_ts"].notna()].merge(
        customers[["customer_id", "customer_state"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    out = (
        df.groupby("customer_state")
        .agg(
            delivered_orders=("order_id", "nunique"),
            late_orders=("late", "sum"),
            median_delivery_days=("delivery_days", "median"),
        )
        .reset_index()
    )
    out["late_pct"] = (100 * out["late_orders"] / out["delivered_orders"]).round(2)
    out["median_delivery_days"] = out["median_delivery_days"].round(2)
    return out.sort_values("delivered_orders", ascending=False).reset_index(drop=True)


def review_vs_delivery(orders: pd.DataFrame, reviews: pd.DataFrame) -> pd.DataFrame:
    """Average review score for late vs on-time deliveries.

    Reviews are one-to-many (an order can carry 2-3 review rows), so they are
    averaged to order grain first; otherwise multi-review orders get extra weight.
    """
    review_order = reviews.groupby("order_id", as_index=False)["review_score"].mean()
    df = orders[orders["is_valid"] & orders["delivered_ts"].notna()].merge(
        review_order, on="order_id", how="inner", validate="one_to_one"
    )
    df["delivery_group"] = df["late"].map({True: "late", False: "on_time"})
    out = (
        df.groupby("delivery_group")
        .agg(
            orders=("order_id", "nunique"),
            avg_review_score=("review_score", "mean"),
            bad_review_pct=("review_score", lambda s: 100 * (s <= 2).mean()),
            five_star_pct=("review_score", lambda s: 100 * (s == 5).mean()),
        )
        .reset_index()
    )
    for col in ("avg_review_score", "bad_review_pct", "five_star_pct"):
        out[col] = out[col].round(3)
    return out


def stage_durations(orders: pd.DataFrame) -> pd.DataFrame:
    """Median days for each leg of the journey, on orders that reached that leg."""
    df = orders
    legs = {
        "placed_to_paid": df["approved_ts"] - df["purchase_ts"],
        "paid_to_shipped": df["carrier_ts"] - df["approved_ts"],
        "shipped_to_delivered": df["delivered_ts"] - df["carrier_ts"],
        "placed_to_delivered": df["delivered_ts"] - df["purchase_ts"],
    }
    rows = []
    for name, delta in legs.items():
        days = delta.dt.total_seconds() / 86400
        days = days.dropna()
        rows.append(
            {
                "leg": name,
                "n": int(len(days)),
                "median_days": round(float(days.median()), 2),
                "p90_days": round(float(days.quantile(0.9)), 2),
                "max_days": round(float(days.max()), 2),
            }
        )
    return pd.DataFrame(rows)
