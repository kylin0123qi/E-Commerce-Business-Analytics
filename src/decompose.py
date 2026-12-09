"""GMV three-factor decomposition (sequential substitution).

    GMV = buyers x (orders / buyers) x (GMV / orders)
        = buyers x orders_per_buyer x aov

Answers "did revenue move because of reach, frequency or basket size". The
method is sequential substitution: hold the earlier factors fixed, swap one
factor at a time. The three contributions always add up to the total change,
which is asserted in code - a decomposition that does not close is a bug, not a
rounding issue.

Known limitation: the order of substitution changes each factor's attributed
share (an interaction effect has to go somewhere). The order is fixed at
buyers -> frequency -> AOV and the result is used for direction, not for precise
causal attribution.
"""

from __future__ import annotations

import pandas as pd


def decompose(
    buyers0: float, freq0: float, aov0: float,
    buyers1: float, freq1: float, aov1: float,
) -> dict[str, float]:
    """Split GMV change between two periods into three factor contributions."""
    gmv0 = buyers0 * freq0 * aov0
    gmv1 = buyers1 * freq1 * aov1

    d_buyers = (buyers1 - buyers0) * freq0 * aov0
    d_freq = buyers1 * (freq1 - freq0) * aov0
    d_aov = buyers1 * freq1 * (aov1 - aov0)

    total = gmv1 - gmv0
    explained = d_buyers + d_freq + d_aov
    if abs(explained - total) > max(1e-6, abs(total) * 1e-9):
        raise AssertionError(f"decomposition does not close: {explained} != {total}")

    return {
        "gmv_start": gmv0,
        "gmv_end": gmv1,
        "gmv_change": total,
        "buyers_start": buyers0,
        "buyers_end": buyers1,
        "freq_start": freq0,
        "freq_end": freq1,
        "aov_start": aov0,
        "aov_end": aov1,
        "contrib_buyers": d_buyers,
        "contrib_freq": d_freq,
        "contrib_aov": d_aov,
        "share_buyers_pct": 100 * d_buyers / total if total else float("nan"),
        "share_freq_pct": 100 * d_freq / total if total else float("nan"),
        "share_aov_pct": 100 * d_aov / total if total else float("nan"),
    }


def period_factors(monthly: pd.DataFrame, months: list[str]) -> dict[str, float]:
    """Aggregate buyers / orders / GMV over a set of months into the three factors.

    Note: buyers are summed across months, not de-duplicated across the period.
    That is deliberate - the decomposition is built on monthly active buyers, so
    a person active in three months counts three times ("buyer-months"). Mixing
    that with a distinct-across-period buyer count would break the identity.
    """
    sub = monthly[monthly["month"].isin(months)]
    buyers = float(sub["buyers"].sum())
    orders = float(sub["orders"].sum())
    gmv = float(sub["gmv"].sum())
    return {
        "buyers": buyers,
        "orders": orders,
        "gmv": gmv,
        "freq": orders / buyers if buyers else float("nan"),
        "aov": gmv / orders if orders else float("nan"),
    }


def month_over_month(monthly: pd.DataFrame) -> pd.DataFrame:
    """Decompose every month's GMV change against the previous month."""
    rows = []
    df = monthly.sort_values("month").reset_index(drop=True)
    for i in range(1, len(df)):
        prev, cur = df.iloc[i - 1], df.iloc[i]
        r = decompose(
            prev["buyers"], prev["orders"] / prev["buyers"], prev["gmv"] / prev["orders"],
            cur["buyers"], cur["orders"] / cur["buyers"], cur["gmv"] / cur["orders"],
        )
        r["month"] = cur["month"]
        rows.append(r)
    out = pd.DataFrame(rows)
    cols = ["month", "gmv_change", "contrib_buyers", "contrib_freq", "contrib_aov",
            "share_buyers_pct", "share_freq_pct", "share_aov_pct"]
    return out[cols].round(2)
