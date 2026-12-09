"""Olist 电商经营分析看板（Streamlit）。

三个标签页对应报告里的三个业务问题：
    经营趋势  -> 增长是买家数驱动还是客单价驱动
    履约时效  -> 漏斗在哪一环漏、延迟有多严重
    用户分层  -> 谁值得运营、复购到底有多低

数据来自 data/processed/olist.duckdb 之外的原始 CSV（通过 src.load 统一口径），
每次交互只做内存过滤，不重复读盘。

启动：
    .venv/Scripts/python.exe -m streamlit run dashboard/app.py --server.port 8502
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import decompose, kpi, load, rfm  # noqa: E402

st.set_page_config(
    page_title="Olist 电商经营分析看板",
    page_icon=":material/storefront:",
    layout="wide",
)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner="正在加载并聚合数据…")
def load_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Item-grain frame for money metrics, order-grain frame for fulfilment."""
    frames = load.load_all()
    orders, customers = frames["orders"], frames["customers"]

    products = frames["products"][["product_id", "product_category_name"]].merge(
        frames["categories"], on="product_category_name", how="left"
    )
    products["category"] = (
        products["product_category_name_english"]
        .fillna(products["product_category_name"])
        .fillna("unknown")
    )

    merged = load.joined_orders_items(orders, frames["items"], customers)
    merged = merged.merge(
        customers[["customer_id", "customer_state"]], on="customer_id", how="left",
        validate="many_to_one",
    )
    merged = merged.merge(
        products[["product_id", "category"]], on="product_id", how="left", validate="many_to_one"
    )
    merged["category"] = merged["category"].fillna("unknown")

    item_cols = [
        "order_id", "month", "customer_unique_id", "customer_state", "category",
        "price", "freight_value", "purchase_ts",
    ]
    items = merged[item_cols].copy()

    reviews = frames["reviews"].groupby("order_id", as_index=False)["review_score"].mean()
    valid = load.valid_window_orders(orders)
    order_cols = [
        "order_id", "month", "purchase_ts", "approved_ts", "carrier_ts",
        "delivered_ts", "late", "delivery_days", "customer_id",
    ]
    order_frame = valid[order_cols].merge(
        customers[["customer_id", "customer_state"]], on="customer_id", how="left",
        validate="many_to_one",
    ).merge(reviews, on="order_id", how="left", validate="one_to_one")

    return items, order_frame


def filter_items(
    items: pd.DataFrame, months: tuple[str, str], cats: list[str], states: list[str]
) -> pd.DataFrame:
    mask = (items["month"] >= months[0]) & (items["month"] <= months[1])
    if cats:
        mask &= items["category"].isin(cats)
    if states:
        mask &= items["customer_state"].isin(states)
    return items[mask]


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def gmv_aov_chart(monthly: pd.DataFrame) -> dict:
    return {
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 0},
        "grid": {"left": 56, "right": 56, "top": 42, "bottom": 32},
        "dataset": {"source": monthly[["month", "gmv", "aov"]].round(2)},
        "xAxis": {"type": "category", "axisLabel": {"rotate": 45}},
        "yAxis": [
            {"type": "value", "name": "GMV (R$)", "axisLabel": {"formatter": "compact"}},
            {"type": "value", "name": "客单价 (R$)", "splitLine": {"show": False}},
        ],
        "series": [
            {"type": "bar", "name": "GMV", "encode": {"x": "month", "y": "gmv"},
             "itemStyle": {"borderRadius": 3}},
            {"type": "line", "name": "客单价", "yAxisIndex": 1, "smooth": True,
             "showSymbol": False, "encode": {"x": "month", "y": "aov"}},
        ],
    }


def buyers_orders_chart(monthly: pd.DataFrame) -> dict:
    return {
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 0},
        "grid": {"left": 56, "right": 24, "top": 42, "bottom": 32},
        "dataset": {"source": monthly[["month", "buyers", "orders"]]},
        "xAxis": {"type": "category", "axisLabel": {"rotate": 45}},
        "yAxis": {"type": "value", "axisLabel": {"formatter": "compact"}},
        "series": [
            {"type": "line", "name": "买家数", "smooth": True, "showSymbol": False,
             "encode": {"x": "month", "y": "buyers"}},
            {"type": "line", "name": "订单数", "smooth": True, "showSymbol": False,
             "encode": {"x": "month", "y": "orders"}, "lineStyle": {"type": "dashed"}},
        ],
    }


def funnel_chart(stages: pd.DataFrame) -> dict:
    labels = {"placed": "下单", "paid": "支付成功", "shipped": "已发货", "delivered": "已妥投"}
    return {
        "tooltip": {"trigger": "item", "formatter": "{b}: {c}"},
        "legend": {"top": 0},
        "series": [
            {
                "type": "funnel",
                "left": "8%",
                "width": "70%",
                "label": {"show": True, "position": "inside", "formatter": "{b} {c}"},
                "data": [
                    {"name": f"{labels[r.stage]}", "value": int(r.orders)}
                    for r in stages.itertuples()
                ],
            }
        ],
    }


def late_trend_chart(monthly_orders: pd.DataFrame) -> dict:
    return {
        "tooltip": {"trigger": "axis", "valueFormatter": "percent"},
        "grid": {"left": 56, "right": 24, "top": 30, "bottom": 32},
        "dataset": {"source": monthly_orders[["month", "late_rate"]]},
        "xAxis": {"type": "category", "axisLabel": {"rotate": 45}},
        "yAxis": {"type": "value", "name": "延迟率", "axisLabel": {"formatter": "percent"}},
        "series": [
            {"type": "bar", "name": "延迟率", "encode": {"x": "month", "y": "late_rate"},
             "itemStyle": {"borderRadius": 3}}
        ],
    }


def review_chart(rv: pd.DataFrame) -> dict:
    return {
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 0},
        "grid": {"left": 48, "right": 24, "top": 42, "bottom": 32},
        "dataset": {"source": rv[["group_label", "avg_review_score"]]},
        "xAxis": {"type": "category"},
        "yAxis": {"type": "value", "name": "平均评分", "min": 0, "max": 5},
        "series": [
            {"type": "bar", "name": "平均评分", "barWidth": "45%",
             "encode": {"x": "group_label", "y": "avg_review_score"},
             "label": {"show": True, "position": "top"}}
        ],
    }


def segment_chart(seg: pd.DataFrame) -> dict:
    return {
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 0},
        "grid": {"left": 48, "right": 24, "top": 42, "bottom": 32},
        "dataset": {"source": seg[["segment_label", "customer_share_pct", "gmv_share_pct"]]},
        "xAxis": {"type": "category", "axisLabel": {"interval": 0, "rotate": 20}},
        "yAxis": {"type": "value", "name": "占比 (%)"},
        "series": [
            {"type": "bar", "name": "客户数占比",
             "encode": {"x": "segment_label", "y": "customer_share_pct"}},
            {"type": "bar", "name": "GMV 占比",
             "encode": {"x": "segment_label", "y": "gmv_share_pct"}},
        ],
    }


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
items, order_frame = load_frames()
all_months = sorted(items["month"].unique())

with st.sidebar:
    st.header("筛选")
    month_range = st.select_slider(
        "月份区间",
        options=all_months,
        value=(all_months[0], all_months[-1]),
        help="数据窗口为 2017-01 至 2018-08，两端为平台爬坡与抽取截断，已在分析中排除。",
    )
    cat_choice = st.multiselect(
        "品类（留空 = 全部）",
        options=sorted(items["category"].unique()),
        default=[],
        help="品类按英文名显示，来自 product_category_name_translation.。",
    )
    state_choice = st.multiselect(
        "客户所在州（留空 = 全部）",
        options=sorted(items["customer_state"].dropna().unique()),
        default=[],
    )
    st.caption(
        "口径：GMV 为商品金额（不含运费），订单数与客单价在订单粒度聚合，"
        "买家数按 customer_unique_id 去重。详见 docs/metrics.md。"
    )

filtered = filter_items(items, month_range, cat_choice, state_choice)
filtered_orders = order_frame[
    (order_frame["month"] >= month_range[0]) & (order_frame["month"] <= month_range[1])
]
if state_choice:
    filtered_orders = filtered_orders[filtered_orders["customer_state"].isin(state_choice)]

st.title("Olist 电商经营分析看板", anchor=False)
st.caption(
    f"巴西 Olist 公开数据集 · 当前筛选 {month_range[0]} ~ {month_range[1]} · "
    f"有商品订单 {filtered['order_id'].nunique():,} 个"
)

if filtered.empty:
    st.warning("当前筛选条件下没有订单，请放宽月份或品类条件。", icon=":material/filter_alt_off:")
    st.stop()

# ---- KPI row -------------------------------------------------------------
totals = {
    "gmv": filtered["price"].sum(),
    "orders": filtered["order_id"].nunique(),
    "buyers": filtered["customer_unique_id"].nunique(),
    "items": len(filtered),
    "freight": filtered["freight_value"].sum(),
}
aov = totals["gmv"] / totals["orders"]
monthly = (
    filtered.groupby("month")
    .agg(gmv=("price", "sum"), orders=("order_id", "nunique"),
         buyers=("customer_unique_id", "nunique"), items=("price", "size"))
    .reset_index()
    .sort_values("month")
)
monthly["aov"] = monthly["gmv"] / monthly["orders"]

with st.container(horizontal=True):
    st.metric("GMV（商品口径）", f"R$ {totals['gmv'] / 1e6:.2f}M",
              border=True, chart_data=monthly["gmv"].to_numpy(), chart_type="bar")
    st.metric("订单数", f"{totals['orders']:,}", border=True,
              chart_data=monthly["orders"].to_numpy(), chart_type="line")
    st.metric("买家数", f"{totals['buyers']:,}", border=True,
              chart_data=monthly["buyers"].to_numpy(), chart_type="line")
    st.metric("客单价", f"R$ {aov:,.2f}", border=True,
              chart_data=monthly["aov"].to_numpy(), chart_type="line")
    st.metric("运费占 GMV", f"{100 * totals['freight'] / totals['gmv']:.1f}%",
              border=True, chart_data=monthly["items"].to_numpy(), chart_type="line")

tab_trend, tab_ops, tab_user = st.tabs(["经营趋势", "履约时效", "用户分层"])

# ---- tab 1 ---------------------------------------------------------------
with tab_trend:
    with st.container(border=True):
        st.subheader("月度 GMV 与客单价")
        st.echarts_chart(
            gmv_aov_chart(monthly), height=360,
            alt="月度 GMV 柱状图与客单价折线，GMV 自 2017 年起持续上升，客单价在 130 至 150 雷亚尔之间波动",
        )

    col1, col2 = st.columns(2)
    with col1, st.container(border=True):
        st.subheader("买家数与订单数")
        st.echarts_chart(
            buyers_orders_chart(monthly), height=320,
            alt="月度买家数与订单数折线，两条线几乎重合，说明人均订单数长期在 1.0 附近",
        )
    with col2, st.container(border=True):
        st.subheader("环比变化的因子贡献")
        st.caption("把每月 GMV 环比变化拆到买家数、人均订单数、客单价三个因子上。")
        if len(monthly) >= 3:
            mom = decompose.month_over_month(monthly)
            st.echarts_chart(
                {
                    "tooltip": {"trigger": "axis"},
                    "legend": {"top": 0},
                    "grid": {"left": 56, "right": 24, "top": 42, "bottom": 32},
                    "dataset": {"source": mom},
                    "xAxis": {"type": "category", "axisLabel": {"rotate": 45}},
                    "yAxis": {"type": "value", "axisLabel": {"formatter": "compact"}},
                    "series": [
                        {"type": "bar", "name": "买家数", "encode": {"x": "month", "y": "contrib_buyers"}},
                        {"type": "bar", "name": "人均订单数", "encode": {"x": "month", "y": "contrib_freq"}},
                        {"type": "bar", "name": "客单价", "encode": {"x": "month", "y": "contrib_aov"}},
                    ],
                },
                height=320,
                alt="逐月 GMV 变化的因子贡献柱状图，买家数贡献最大，客单价多为负贡献",
            )
        else:
            st.info("至少选择 3 个月才能计算环比贡献。", icon=":material/info:")

    with st.container(border=True):
        st.subheader("月度经营明细")
        st.dataframe(
            monthly.assign(gmv=monthly["gmv"].round(2), aov=monthly["aov"].round(2)),
            hide_index=True, height=260,
            alt="月度 GMV、订单数、买家数、客单价明细表",
        )
        st.download_button(
            "下载月度明细 CSV",
            monthly.to_csv(index=False).encode("utf-8-sig"),
            file_name="monthly_kpis.csv",
            mime="text/csv",
            icon=":material/download:",
        )

# ---- tab 2 ---------------------------------------------------------------
with tab_ops:
    stages = pd.DataFrame(
        [
            {"stage": "placed", "orders": len(filtered_orders)},
            {"stage": "paid", "orders": int(filtered_orders["approved_ts"].notna().sum())},
            {"stage": "shipped", "orders": int(filtered_orders["carrier_ts"].notna().sum())},
            {"stage": "delivered", "orders": int(filtered_orders["delivered_ts"].notna().sum())},
        ]
    )
    col1, col2 = st.columns([1.1, 1])
    with col1, st.container(border=True):
        st.subheader("履约漏斗")
        st.caption("Olist 无浏览日志，这是下单之后的履约漏斗，不是浏览转化漏斗。")
        st.echarts_chart(
            funnel_chart(stages), height=340,
            alt="履约漏斗，下单 9.8 万单，支付成功 9.8 万单，发货 9.7 万单，妥投 9.6 万单，整体流失不足 2%",
        )
    with col2, st.container(border=True):
        st.subheader("延迟送达对评分的影响")
        rv = (
            filtered_orders[filtered_orders["delivered_ts"].notna()]
            .dropna(subset=["review_score"])
            .assign(group_label=lambda d: d["late"].map({True: "延迟送达", False: "准时送达"}))
            .groupby("group_label", as_index=False)
            .agg(avg_review_score=("review_score", "mean"),
                 orders=("order_id", "nunique"))
        )
        rv["avg_review_score"] = rv["avg_review_score"].round(2)
        st.echarts_chart(
            review_chart(rv), height=250,
            alt="延迟送达订单平均评分约 2.6 分，准时送达约 4.3 分",
        )
        st.dataframe(rv, hide_index=True, alt="延迟与准时订单的平均评分对比表")

    with st.container(border=True):
        st.subheader("月度延迟率")
        mo = filtered_orders[filtered_orders["delivered_ts"].notna()].copy()
        late_month = (
            mo.groupby("month")
            .agg(orders=("order_id", "nunique"), late=("late", "sum"))
            .reset_index()
        )
        late_month["late_rate"] = late_month["late"] / late_month["orders"]
        st.echarts_chart(
            late_trend_chart(late_month), height=300,
            alt="月度延迟率柱状图，2017 年 11 月、2018 年 2 月和 3 月出现明显高峰",
        )

    col3, col4 = st.columns(2)
    with col3, st.container(border=True):
        st.subheader("各州延迟率")
        state_late = (
            filtered_orders[filtered_orders["delivered_ts"].notna()]
            .groupby("customer_state")
            .agg(orders=("order_id", "nunique"), late=("late", "sum"))
            .reset_index()
        )
        state_late["late_pct"] = (100 * state_late["late"] / state_late["orders"]).round(2)
        state_late = state_late[state_late["orders"] >= 50].sort_values("late_pct", ascending=False)
        st.dataframe(
            state_late[["customer_state", "orders", "late", "late_pct"]].head(10),
            hide_index=True, height=280,
            alt="延迟率最高的十个州，AL 与 MA 居前",
        )
    with col4, st.container(border=True):
        st.subheader("履约耗时（中位数）")
        legs = pd.DataFrame(
            {
                "leg": ["下单→支付", "支付→发货", "发货→妥投"],
                "days": [
                    (filtered_orders["approved_ts"] - filtered_orders["purchase_ts"]).dt.total_seconds() / 86400,
                    (filtered_orders["carrier_ts"] - filtered_orders["approved_ts"]).dt.total_seconds() / 86400,
                    (filtered_orders["delivered_ts"] - filtered_orders["carrier_ts"]).dt.total_seconds() / 86400,
                ],
            }
        )
        legs = (
            legs.explode("days")
            .dropna()
            .groupby("leg", as_index=False)["days"]
            .median()
            .assign(days=lambda d: d["days"].round(2))
        )
        st.dataframe(legs, hide_index=True, height=280,
                     alt="履约各阶段耗时中位数表：下单到支付、支付到发货、发货到妥投")

# ---- tab 3 ---------------------------------------------------------------
with tab_user:
    per_cust = (
        filtered.groupby("customer_unique_id")
        .agg(orders=("order_id", "nunique"), monetary=("price", "sum"),
             last_ts=("purchase_ts", "max"))
        .reset_index()
    )
    per_cust["recency_days"] = (pd.Timestamp("2018-08-31") - per_cust["last_ts"].dt.normalize()).dt.days
    repeat_rate = 100 * (per_cust["orders"] >= 2).mean()

    with st.container(horizontal=True):
        st.metric("复购率（≥2 单）", f"{repeat_rate:.2f}%", border=True)
        st.metric("复购客户数", f"{int((per_cust['orders'] >= 2).sum()):,}", border=True)
        st.metric("人均订单数", f"{per_cust['orders'].mean():.4f}", border=True)

    segmented = rfm.assign_segment(
        rfm.score_rfm(rfm.customer_rfm(per_cust, per_cust.set_index("customer_unique_id")["monetary"]))
    )
    seg = rfm.segment_summary(segmented)
    with st.container(border=True):
        st.subheader("RFM 分层：客户占比 vs GMV 占比")
        st.caption("分层只用 R 与 M：F 维度在本数据集上几乎恒为 1，强行五分只会制造噪声。")
        st.echarts_chart(
            segment_chart(seg), height=340,
            alt="RFM 分层柱状图，高价值流失风险与高价值活跃两块客户合计约四成，贡献约七成六的 GMV",
        )
    st.dataframe(
        seg[["segment_label", "customers", "customer_share_pct", "gmv_share_pct",
             "avg_monetary", "repeat_rate_pct"]],
        hide_index=True,
        alt="RFM 分层明细：客户数、客户占比、GMV 占比、客均金额、复购率",
    )
    st.download_button(
        "下载分层明细 CSV",
        seg.to_csv(index=False).encode("utf-8-sig"),
        file_name="rfm_segments.csv",
        mime="text/csv",
        icon=":material/download:",
    )

st.divider()
st.caption(
    "数据口径与已知局限见 data/README.md；指标定义见 docs/metrics.md；"
    "分析结论见 reports/03_analysis_findings.md。所有比例均为观察性统计，不含因果推断。"
)
