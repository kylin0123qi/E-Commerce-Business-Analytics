"""KPI definitions (pandas implementation).

Every function here has a mirrored SQL query in `sql/02_sales_kpis.sql`.
`scripts/04_reconcile.py` runs both and fails if any number differs.

Grain rules (see data/README.md):
  * GMV, AOV and order counts are computed on the *order* grain;
  * money is summed on the *order item* grain (one row per item), so an order
    with 3 items contributes 3 price rows but counts once;
  * buyers are distinct `customer_unique_id`, never `customer_id`.
"""

from __future__ import annotations

import pandas as pd


def total_kpis(merged: pd.DataFrame) -> dict[str, float]:
    """Headline numbers for the valid window, goods-value basis (freight excluded)."""
    gmv = float(merged["price"].sum())
    freight = float(merged["freight_value"].sum())
    orders = int(merged["order_id"].nunique())
    buyers = int(merged["customer_unique_id"].nunique())
    items = int(len(merged))
    return {
        "orders": orders,
        "buyers": buyers,
        "items": items,
        "gmv": round(gmv, 2),
        "freight": round(freight, 2),
        "aov": round(gmv / orders, 2),
        "orders_per_buyer": round(orders / buyers, 4),
        "units_per_order": round(items / orders, 4),
        "avg_unit_price": round(gmv / items, 4),
        "freight_ratio_pct": round(100 * freight / gmv, 4),
    }


def monthly_kpis(merged: pd.DataFrame) -> pd.DataFrame:
    """Month-by-month operating metrics plus month-over-month GMV growth."""
    g = merged.groupby("month")
    out = pd.DataFrame(
        {
            "orders": g["order_id"].nunique(),
            "buyers": g["customer_unique_id"].nunique(),
            "items": g.size(),
            "gmv": g["price"].sum(),
            "freight": g["freight_value"].sum(),
        }
    ).sort_index()

    out["aov"] = out["gmv"] / out["orders"]
    out["units_per_order"] = out["items"] / out["orders"]
    out["avg_unit_price"] = out["gmv"] / out["items"]
    out["freight_ratio_pct"] = 100 * out["freight"] / out["gmv"]
    out["gmv_mom_pct"] = out["gmv"].pct_change() * 100
    out["orders_mom_pct"] = out["orders"].pct_change() * 100
    out["aov_mom_pct"] = out["aov"].pct_change() * 100
    out["gmv_cum"] = out["gmv"].cumsum()

    for col in ("gmv", "freight", "aov", "avg_unit_price"):
        out[col] = out[col].round(2)
    for col in ("units_per_order", "freight_ratio_pct", "gmv_mom_pct", "orders_mom_pct", "aov_mom_pct"):
        out[col] = out[col].round(4)
    return out.reset_index()


def status_mix(orders: pd.DataFrame) -> pd.DataFrame:
    """Status distribution inside the analysis window (all statuses, not just valid)."""
    win = orders[
        (orders["purchase_ts"] >= pd.Timestamp("2017-01-01"))
        & (orders["purchase_ts"] < pd.Timestamp("2018-09-01"))
    ]
    out = win["status"].value_counts().rename_axis("status").reset_index(name="orders")
    out["pct"] = (100 * out["orders"] / out["orders"].sum()).round(2)
    return out


def category_kpis(merged: pd.DataFrame, products: pd.DataFrame, categories: pd.DataFrame) -> pd.DataFrame:
    """GMV, orders and average price by product category (English name where known)."""
    dim = products[["product_id", "product_category_name"]].merge(
        categories, on="product_category_name", how="left"
    )
    dim["category"] = dim["product_category_name_english"].fillna(
        dim["product_category_name"]
    )
    dim["category"] = dim["category"].fillna("unknown")

    df = merged.merge(
        dim[["product_id", "category"]], on="product_id", how="left", validate="many_to_one"
    )
    df["category"] = df["category"].fillna("unknown")

    g = df.groupby("category")
    out = pd.DataFrame(
        {
            "orders": g["order_id"].nunique(),
            "items": g.size(),
            "gmv": g["price"].sum(),
        }
    )
    out["aov"] = out["gmv"] / out["orders"]
    out["share_pct"] = 100 * out["gmv"] / out["gmv"].sum()
    return (
        out.sort_values("gmv", ascending=False)
        .reset_index()
        .round({"gmv": 2, "aov": 2, "share_pct": 4})
    )
