"""Shared loading layer: one place that decides how raw CSVs become typed frames.

All analysis code (pandas and SQL) must start from here or from the equivalent
DuckDB tables built by `scripts/02_build_duckdb.py`, so the two paths cannot
drift apart silently.

Conventions enforced here:
  * the analysis window is 2017-01-01 (inclusive) to 2018-09-01 (exclusive);
  * an order is "valid" when its status is not canceled/unavailable;
  * customer identity is `customer_unique_id`, never `customer_id`.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
DB_PATH = PROCESSED / "olist.duckdb"

# Inclusive start, exclusive end. See data/README.md section 4.4.
WINDOW_START = pd.Timestamp("2017-01-01")
WINDOW_END = pd.Timestamp("2018-09-01")

INVALID_STATUSES = ("canceled", "unavailable")

ORDER_DATES = [
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
]


def _read(name: str, **kwargs) -> pd.DataFrame:
    return pd.read_csv(RAW / name, **kwargs)


def load_orders() -> pd.DataFrame:
    """Orders with parsed timestamps, validity flag, month label and durations."""
    df = _read("olist_orders_dataset.csv")
    for col in ORDER_DATES:
        df[col] = pd.to_datetime(df[col], errors="coerce")

    df = df.rename(
        columns={
            "order_purchase_timestamp": "purchase_ts",
            "order_approved_at": "approved_ts",
            "order_delivered_carrier_date": "carrier_ts",
            "order_delivered_customer_date": "delivered_ts",
            "order_estimated_delivery_date": "estimated_ts",
            "order_status": "status",
        }
    )
    df["is_valid"] = ~df["status"].isin(INVALID_STATUSES)
    df["month"] = df["purchase_ts"].dt.to_period("M").astype(str)
    df["is_delivered"] = df["delivered_ts"].notna()
    df["delivery_days"] = (
        df["delivered_ts"] - df["purchase_ts"]
    ).dt.total_seconds() / 86400
    df["late"] = df["is_delivered"] & (df["delivered_ts"] > df["estimated_ts"])
    return df


def load_items() -> pd.DataFrame:
    df = _read("olist_order_items_dataset.csv")
    df["shipping_limit_date"] = pd.to_datetime(df["shipping_limit_date"], errors="coerce")
    return df


def load_customers() -> pd.DataFrame:
    return _read("olist_customers_dataset.csv")


def load_payments() -> pd.DataFrame:
    return _read("olist_order_payments_dataset.csv")


def load_reviews() -> pd.DataFrame:
    df = _read("olist_order_reviews_dataset.csv")
    for col in ("review_creation_date", "review_answer_timestamp"):
        df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def load_products() -> pd.DataFrame:
    return _read("olist_products_dataset.csv")


def load_sellers() -> pd.DataFrame:
    return _read("olist_sellers_dataset.csv")


def load_categories() -> pd.DataFrame:
    return _read("product_category_name_translation.csv")


def load_geo_zip() -> pd.DataFrame:
    """One coordinate per zip prefix (median), so joins cannot inflate rows."""
    geo = _read(
        "olist_geolocation_dataset.csv",
        usecols=["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"],
    )
    out = (
        geo.groupby("geolocation_zip_code_prefix", as_index=False)
        .agg(lat=("geolocation_lat", "median"), lng=("geolocation_lng", "median"))
        .rename(columns={"geolocation_zip_code_prefix": "zip_code_prefix"})
    )
    assert out["zip_code_prefix"].is_unique
    return out


def load_all() -> dict[str, pd.DataFrame]:
    return {
        "orders": load_orders(),
        "items": load_items(),
        "customers": load_customers(),
        "payments": load_payments(),
        "reviews": load_reviews(),
        "products": load_products(),
        "sellers": load_sellers(),
        "categories": load_categories(),
    }


def window_mask(orders: pd.DataFrame) -> pd.Series:
    return (orders["purchase_ts"] >= WINDOW_START) & (orders["purchase_ts"] < WINDOW_END)


def valid_window_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """Orders used by every KPI: inside the window and not canceled/unavailable."""
    return orders[window_mask(orders) & orders["is_valid"]].copy()


def joined_orders_items(
    orders: pd.DataFrame, items: pd.DataFrame, customers: pd.DataFrame
) -> pd.DataFrame:
    """Valid window orders joined to their line items and customer identity.

    Row count check: the join must produce exactly one row per order_item row of
    those orders -- anything else means a one-to-many join crept in.
    """
    base = valid_window_orders(orders)
    merged = base.merge(items, on="order_id", how="inner", validate="one_to_many")
    merged = merged.merge(
        customers[["customer_id", "customer_unique_id"]],
        on="customer_id",
        how="left",
        validate="many_to_one",
    )
    expected = int(items["order_id"].isin(base["order_id"]).sum())
    if len(merged) != expected:
        raise AssertionError(f"join inflated rows: {len(merged)} != {expected}")
    return merged


def assert_row_count_unchanged(before: int, after: int, label: str) -> None:
    if before != after:
        raise AssertionError(f"{label}: row count changed {before} -> {after}")
