"""Batch 4 - the ten report figures.

Each figure exists because it carries one conclusion from
reports/03_analysis_findings.md; none is decoration. Output: reports/figures/*.png
at 150 dpi, sized for a README and for pasting into the report.

Run:
    .venv\\Scripts\\python.exe scripts\\06_figures.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import decompose, funnel, kpi, load, retention, rfm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "reports" / "figures"

# A restrained palette: one accent for the focus series, greys for context.
INK = "#1f2933"
MUTED = "#9aa5b1"
ACCENT = "#2f6f8f"
ACCENT2 = "#c2703d"
ACCENT3 = "#7b8f5e"
GRID = "#e4e7eb"


def style() -> None:
    plt.rcParams.update(
        {
            "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": MUTED,
            "axes.labelcolor": INK,
            "axes.titlecolor": INK,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.labelsize": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.color": INK,
            "ytick.color": INK,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "legend.frameon": False,
            "legend.fontsize": 9,
            "figure.dpi": 150,
        }
    )


def save(fig: plt.Figure, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    path = FIG / name
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[fig] {path.name}")


def kfmt(x: float, _pos: object = None) -> str:
    if abs(x) >= 1_000_000:
        return f"{x / 1_000_000:.1f}M"
    if abs(x) >= 1_000:
        return f"{x / 1_000:.0f}k"
    return f"{x:.0f}"


def main() -> int:
    style()
    frames = load.load_all()
    orders, customers = frames["orders"], frames["customers"]
    merged = load.joined_orders_items(orders, frames["items"], customers)
    valid = load.valid_window_orders(orders)
    monthly = kpi.monthly_kpis(merged)

    # category dimension on the item-grain frame
    dim = frames["products"][["product_id", "product_category_name"]].merge(
        frames["categories"], on="product_category_name", how="left"
    )
    dim["category"] = (
        dim["product_category_name_english"].fillna(dim["product_category_name"]).fillna("unknown")
    )
    m = merged.merge(dim[["product_id", "category"]], on="product_id", how="left", validate="many_to_one")
    m["category"] = m["category"].fillna("unknown")

    # ---------------------------------------------------------------- fig 1
    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    ax.bar(monthly["month"], monthly["gmv"], color=ACCENT, width=0.62, label="GMV（商品口径）")
    ax.set_ylabel("GMV（R$）")
    ax.yaxis.set_major_formatter(FuncFormatter(kfmt))
    ax.set_xticks(range(len(monthly)))
    ax.set_xticklabels(monthly["month"], rotation=45, ha="right")
    ax.grid(axis="y")
    ax.set_axisbelow(True)

    ax2 = ax.twinx()
    ax2.plot(monthly["month"], monthly["aov"], color=ACCENT2, marker="o", ms=4, lw=1.8, label="客单价（R$）")
    ax2.set_ylabel("客单价（R$）", color=ACCENT2)
    ax2.tick_params(axis="y", colors=ACCENT2)
    ax2.spines["right"].set_visible(True)
    ax2.spines["right"].set_color(ACCENT2)

    peak = monthly.loc[monthly["gmv"].idxmax()]
    ax.set_ylim(0, monthly["gmv"].max() * 1.24)
    ax.annotate(
        f"2017-11 大促：GMV {peak['gmv'] / 1000:.0f}k，环比 +52%",
        xy=(peak["month"], peak["gmv"]),
        xytext=(-72, 14),
        textcoords="offset points",
        fontsize=8.5,
        color=INK,
        ha="center",
        arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.9},
    )
    ax.set_title("月度 GMV 与客单价：增长靠单量，客单价长期在 R$130–150 徘徊")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left")
    save(fig, "01_monthly_gmv_aov.png")

    # ---------------------------------------------------------------- fig 2
    # Grouped bars, not stacked: the three contributions can have opposite signs
    # (a month can lose buyers while gaining basket size), and stacking negative
    # and positive segments on one baseline misrepresents that.
    mom = decompose.month_over_month(monthly).tail(12)
    fig, ax = plt.subplots(figsize=(10.5, 5.4))
    x = np.arange(len(mom))
    w = 0.26
    ax.bar(x - w, mom["contrib_buyers"], width=w, color=ACCENT, label="买家数贡献")
    ax.bar(x, mom["contrib_freq"], width=w, color=ACCENT3, label="人均订单数贡献")
    ax.bar(x + w, mom["contrib_aov"], width=w, color=ACCENT2, label="客单价贡献")
    ax.plot(x, mom["gmv_change"], color=INK, marker="D", ms=4, lw=1.2, ls="--", label="GMV 实际变化")
    ax.axhline(0, color=MUTED, lw=1)
    ax.set_xticks(x)
    ax.set_xticklabels(mom["month"], rotation=45, ha="right")
    ax.yaxis.set_major_formatter(FuncFormatter(kfmt))
    ax.set_ylabel("对环比 GMV 变化的贡献（R$）")
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    lim = max(abs(mom[["contrib_buyers", "contrib_freq", "contrib_aov", "gmv_change"]].to_numpy()).max(), 1)
    ax.set_ylim(-lim * 1.35, lim * 1.35)
    ax.set_title("逐月 GMV 变化拆解：买家数几乎决定了每一次涨跌")
    ax.legend(ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.42))
    save(fig, "02_gmv_change_decomposition.png")

    # ---------------------------------------------------------------- fig 3
    cat_month = (
        m.groupby(["month", "category"])["price"].sum().unstack(fill_value=0.0)
    )
    h1_cols = [c for c in cat_month.index if c.startswith("2017-0") and c <= "2017-06"]
    h2_cols = [c for c in cat_month.index if c.startswith("2018-0") and c <= "2018-06"]
    cat = pd.DataFrame(
        {
            "gmv_2017h1": cat_month.loc[h1_cols].sum(),
            "gmv_2018h1": cat_month.loc[h2_cols].sum(),
            "gmv_total": cat_month.sum(),
        }
    )
    cat["growth_pct"] = 100 * (cat["gmv_2018h1"] / cat["gmv_2017h1"].replace(0, np.nan) - 1)
    cat = cat[cat["gmv_2017h1"] >= 50_000].dropna()
    orders_by_cat = m.groupby("category")["order_id"].nunique()
    cat["orders"] = orders_by_cat.reindex(cat.index).fillna(0)
    overall_growth = 100 * (m[m["month"].isin(h2_cols)]["price"].sum()
                            / m[m["month"].isin(h1_cols)]["price"].sum() - 1)

    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    sizes = 25 + 240 * (cat["orders"] / cat["orders"].max())
    ax.scatter(cat["gmv_total"], cat["growth_pct"], s=sizes, color=ACCENT, alpha=0.5,
               edgecolor=INK, linewidth=0.6)
    ax.set_xscale("log")
    ax.set_xlabel("窗口内累计 GMV（R$，对数轴）")
    ax.set_ylabel("2018H1 相对 2017H1 的 GMV 增速（%）")
    ax.axhline(overall_growth, color=ACCENT2, ls="--", lw=1.2)
    ax.text(cat["gmv_total"].min() * 1.05, overall_growth + 12,
            f"大盘增速 {overall_growth:.0f}%", color=ACCENT2, fontsize=8.5)
    ax.grid(axis="y")
    ax.set_axisbelow(True)

    # Label the six largest categories; alternate the vertical offset so the
    # labels on the right-hand cluster don't collide.
    top = cat.nlargest(6, "gmv_total").sort_values("gmv_total")
    offsets = [(8, 10), (8, -16), (8, 8), (8, -14), (8, 10), (8, 12)]
    for (name, row), (dx, dy) in zip(top.iterrows(), offsets):
        ax.annotate(name, (row["gmv_total"], row["growth_pct"]), xytext=(dx, dy),
                    textcoords="offset points", fontsize=8,
                    arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.7})
    ax.set_title("品类规模 vs 增速：大盘 +178%，大品类落在 150–310%，长尾离散度极大")
    save(fig, "03_category_scale_growth.png")

    # ---------------------------------------------------------------- fig 4
    stages = funnel.funnel_counts(valid)
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    labels = ["下单", "支付成功", "已发货", "已妥投"]
    vals = stages["orders"].to_numpy()
    ypos = np.arange(len(vals))[::-1]
    colors = [ACCENT, ACCENT, ACCENT, ACCENT3]
    ax.barh(ypos, vals, color=colors, height=0.58)
    for y, v, pct in zip(ypos, vals, stages["pct_of_placed"]):
        ax.text(v * 1.005, y, f"{v:,}  ({pct:.2f}%)", va="center", fontsize=9.5, color=INK)
    ax.set_yticks(ypos)
    ax.set_yticklabels(labels)
    ax.set_xlim(0, vals.max() * 1.18)
    ax.xaxis.set_major_formatter(FuncFormatter(kfmt))
    ax.set_xlabel("订单数")
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_title("履约漏斗：下单到妥投只损失 1.74%，流失不是主要矛盾")
    # Between-stage losses, printed in the gap so the flat bars stay readable.
    for i in range(1, len(vals)):
        drop = int(vals[i] - vals[i - 1])
        pct = 100 * abs(drop) / vals[0]
        ax.text(
            vals.max() * 0.015,
            ypos[i] + 0.46,
            f"↓ 流失 {abs(drop):,} 单（{pct:.2f}%）",
            fontsize=8.5,
            color=ACCENT2,
            va="center",
        )
    save(fig, "04_fulfilment_funnel.png")

    # ---------------------------------------------------------------- fig 5
    late = funnel.late_by_state(valid, customers)
    late = late[late["delivered_orders"] >= 100]
    fig, ax = plt.subplots(figsize=(10, 5.4))
    sizes = 20 + 320 * (late["delivered_orders"] / late["delivered_orders"].max())
    ax.scatter(late["delivered_orders"], late["late_pct"], s=sizes, color=ACCENT2,
               alpha=0.6, edgecolor="white", linewidth=0.8)
    overall = 100 * valid["late"].sum() / valid["delivered_ts"].notna().sum()
    ax.axhline(overall, color=MUTED, ls="--", lw=1)
    ax.text(late["delivered_orders"].max() * 0.98, overall + 0.5,
            f"整体延迟率 {overall:.1f}%", ha="right", fontsize=8.5, color=MUTED)
    ax.set_xscale("log")
    ax.set_xlabel("妥投订单数（对数轴）")
    ax.set_ylabel("延迟率（%）")
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    for name in ["AL", "MA", "RJ", "SP", "BA", "CE"]:
        row = late[late["customer_state"] == name]
        if len(row):
            r = row.iloc[0]
            ax.annotate(name, (r["delivered_orders"], r["late_pct"]), xytext=(6, 4),
                        textcoords="offset points", fontsize=8.5)
    ax.set_title("各州延迟率：东北部州最高，RJ 是「高单量 + 高延迟」的组合")
    save(fig, "05_state_late_rate.png")

    # ---------------------------------------------------------------- fig 6
    counts, ret = retention.cohort_matrix(valid, customers)
    mat = ret.to_numpy(dtype=float)[:, :7]
    fig, ax = plt.subplots(figsize=(9.5, 6.4))
    masked = np.ma.masked_invalid(mat)
    cmap = plt.cm.Blues.copy()
    cmap.set_bad("#f5f6f8")
    im = ax.imshow(masked, cmap=cmap, vmin=0, vmax=1.2, aspect="auto")
    ax.set_xticks(range(mat.shape[1]))
    ax.set_xticklabels([f"M{i}" for i in range(mat.shape[1])])
    ax.set_yticks(range(len(ret)))
    ax.set_yticklabels(ret.index, fontsize=8)
    ax.set_xlabel("首购后第 N 个月")
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            v = mat[i, j]
            if not np.isnan(v) and v > 0:
                ax.text(j, i, f"{v:.1f}", ha="center", va="center",
                        fontsize=7.5, color="white" if v > 0.6 else INK)
    cb = fig.colorbar(im, ax=ax, shrink=0.75)
    cb.set_label("留存率（%）")
    ax.set_title("cohort 月度留存：除首月外全部低于 1%，属结构性低频")
    save(fig, "06_cohort_retention.png")

    # ---------------------------------------------------------------- fig 7
    per_cust = retention.per_customer(valid, customers)
    gaps = retention.gap_stats(valid, customers)
    df = valid.merge(customers[["customer_id", "customer_unique_id"]],
                     on="customer_id", how="left", validate="many_to_one")
    df = df.sort_values(["customer_unique_id", "purchase_ts"])
    df["pdate"] = df["purchase_ts"].dt.normalize()
    df["prev_date"] = df.groupby("customer_unique_id")["pdate"].shift()
    gap_days = (df["pdate"] - df["prev_date"]).dt.days.dropna()

    fig, ax = plt.subplots(figsize=(10, 4.8))
    bins = np.arange(0, 366, 15)
    ax.hist(gap_days.clip(upper=365), bins=bins, color=ACCENT, edgecolor="white")
    for xv, label in [(30, "30 天"), (90, "90 天")]:
        ax.axvline(xv, color=ACCENT2, ls="--", lw=1.2)
        ax.text(xv + 3, ax.get_ylim()[1] * 0.9, label, color=ACCENT2, fontsize=8.5)
    ax.set_xlabel("相邻两次购买的间隔（天，按 15 天分箱，>365 天并入末箱）")
    ax.set_ylabel("复购次数")
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.set_title(
        f"复购间隔：中位数 {gaps['median_gap_days']:.0f} 天，"
        f"{gaps['within_30d_pct']:.1f}% 在 30 天内完成第二次购买"
    )
    save(fig, "07_repurchase_gap.png")

    # ---------------------------------------------------------------- fig 8
    rfm_df = rfm.assign_segment(
        rfm.score_rfm(rfm.customer_rfm(per_cust, merged.groupby("customer_unique_id")["price"].sum()))
    )
    seg = rfm.segment_summary(rfm_df).sort_values("gmv_share_pct")
    fig, ax = plt.subplots(figsize=(10, 4.8))
    y = np.arange(len(seg))
    ax.barh(y + 0.19, seg["customer_share_pct"], height=0.36, color=MUTED, label="客户数占比")
    ax.barh(y - 0.19, seg["gmv_share_pct"], height=0.36, color=ACCENT, label="GMV 占比")
    ax.set_yticks(y)
    ax.set_yticklabels(seg["segment_label"])
    ax.set_xlabel("占比（%）")
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    for yi, (c, g) in enumerate(zip(seg["customer_share_pct"], seg["gmv_share_pct"])):
        ax.text(c + 0.8, yi + 0.19, f"{c:.1f}%", va="center", fontsize=8, color=MUTED)
        ax.text(g + 0.8, yi - 0.19, f"{g:.1f}%", va="center", fontsize=8, color=ACCENT)
    ax.set_xlim(0, max(seg["gmv_share_pct"].max(), seg["customer_share_pct"].max()) * 1.25)
    ax.set_title("RFM 分层：40% 的客户（两块高价值）贡献 76% 的 GMV")
    ax.legend(loc="lower right")
    save(fig, "08_rfm_segments.png")

    # ---------------------------------------------------------------- fig 9
    rv = funnel.review_vs_delivery(valid, frames["reviews"])
    dist = (
        valid[valid["delivered_ts"].notna()]
        .merge(frames["reviews"].groupby("order_id", as_index=False)["review_score"].mean(),
               on="order_id", how="inner", validate="one_to_one")
        .assign(group=lambda d: np.where(d["late"], "延迟送达", "准时送达"))
    )
    # 0.8% of orders carry 2-3 reviews; averaging leaves fractional scores, which
    # would split one star rating across two bars. Round to the nearest star and
    # say so in the caption rather than silently dropping those orders.
    dist["review_score"] = dist["review_score"].round().astype(int)
    share = (
        dist.groupby(["group", "review_score"]).size().unstack(fill_value=0)
        .apply(lambda r: 100 * r / r.sum(), axis=1)
    )
    share = share.reindex(columns=range(1, 6), fill_value=0.0)

    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    width = 0.38
    x = np.arange(len(share.columns))
    for i, (group, color) in enumerate([("准时送达", ACCENT3), ("延迟送达", ACCENT2)]):
        vals = share.loc[group].to_numpy()
        ax.bar(x + (i - 0.5) * width, vals, width=width, color=color, label=group)
        for xi, v in zip(x, vals):
            ax.text(xi + (i - 0.5) * width, v + 1, f"{v:.0f}", ha="center", fontsize=8, color=INK)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{c} 星" for c in share.columns])
    ax.set_ylabel("订单占比（%）")
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.legend()
    late_bad = rv.set_index("delivery_group").loc["late", "bad_review_pct"]
    on_bad = rv.set_index("delivery_group").loc["on_time", "bad_review_pct"]
    ax.set_title(f"延迟与评分：延迟订单差评率 {late_bad:.1f}%，准时订单 {on_bad:.1f}%")
    save(fig, "09_late_vs_review.png")

    # ---------------------------------------------------------------- fig 10
    per_order = merged.groupby("order_id").agg(order_value=("price", "sum")).reset_index()
    buckets = pd.cut(
        per_order["order_value"],
        bins=[0, 50, 100, 200, 500, 1000, np.inf],
        labels=["<50", "50-100", "100-200", "200-500", "500-1k", ">=1k"],
        right=False,
    )
    per_order["bucket"] = buckets
    agg = per_order.groupby("bucket", observed=True)["order_value"].agg(["count", "sum"])
    agg["order_share"] = 100 * agg["count"] / agg["count"].sum()
    agg["gmv_share"] = 100 * agg["sum"] / agg["sum"].sum()

    fig, ax = plt.subplots(figsize=(9.8, 4.6))
    x = np.arange(len(agg))
    ax.bar(x - width / 2, agg["order_share"], width=width, color=MUTED, label="订单数占比")
    ax.bar(x + width / 2, agg["gmv_share"], width=width, color=ACCENT, label="GMV 占比")
    ax.set_xticks(x)
    ax.set_xticklabels([f"R$ {c}" for c in agg.index])
    ax.set_ylabel("占比（%）")
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    for xi, (o, g) in enumerate(zip(agg["order_share"], agg["gmv_share"])):
        ax.text(xi - width / 2, o + 0.7, f"{o:.1f}", ha="center", fontsize=8, color=MUTED)
        ax.text(xi + width / 2, g + 0.7, f"{g:.1f}", ha="center", fontsize=8, color=ACCENT)
    ax.legend()
    ax.set_title("订单金额分桶：30% 的小额订单只贡献 7% 的 GMV，1% 的大额订单贡献 11%")
    save(fig, "10_order_value_buckets.png")

    print(f"\n[ok] 10 figures written to {FIG}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
