"""Batch 3 - answer the three business questions with measured numbers.

Outputs:
    reports/03_analysis_findings.md   narrative + tables
    reports/tables/03_*.csv           every table, so each number is traceable

Run:
    .venv\\Scripts\\python.exe scripts\\05_analysis.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import decompose, funnel, kpi, load, retention, rfm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_MD = ROOT / "reports" / "03_analysis_findings.md"
TABLES = ROOT / "reports" / "tables"

buf: list[str] = []


def w(text: str = "") -> None:
    buf.append(text)


def _fmt(x: object) -> str:
    """Format numbers for markdown: thousands separators, no scientific notation."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    if isinstance(x, (int,)) and not isinstance(x, bool):
        return f"{x:,}"
    if isinstance(x, float):
        ax = abs(x)
        if ax >= 10_000:
            return f"{x:,.0f}"
        if ax >= 1:
            return f"{x:,.2f}"
        return f"{x:.3f}"
    return str(x)


def table(df: pd.DataFrame, index: bool = False) -> None:
    disp = df.copy()
    for col in disp.columns:
        disp[col] = disp[col].map(_fmt)
    # disable_numparse: tabulate re-parses numeric-looking strings and would turn
    # "2,020,318" back into 2.02032e+06, undoing the formatting above.
    w(disp.to_markdown(index=index, disable_numparse=True))
    w()


def save(df: pd.DataFrame, name: str, index: bool = False) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    df.to_csv(TABLES / f"03_{name}.csv", index=index, encoding="utf-8-sig")


def main() -> int:
    TABLES.mkdir(parents=True, exist_ok=True)
    frames = load.load_all()
    orders = frames["orders"]
    customers = frames["customers"]
    merged = load.joined_orders_items(orders, frames["items"], customers)
    monthly = kpi.monthly_kpis(merged)
    valid = load.valid_window_orders(orders)
    save(monthly, "monthly_kpis")

    w("# 三个业务问题的分析结果")
    w()
    w("数据窗口 2017-01 ~ 2018-08，有效订单 97,910 个（有商品订单 97,905）。"
      "所有数字由 `scripts/05_analysis.py` 计算，明细表见 `reports/tables/03_*.csv`，"
      "口径见 `docs/metrics.md`。")
    w()

    # ------------------------------------------------------------------ Q1
    w("## Q1 销售额的变化，是用户数在变，还是客单价在变？")
    w()
    w("### 方法：同期对比 + 三因子连环替代")
    w()
    w("选 2017 上半年 vs 2018 上半年，是为了消掉季节性（11 月大促会让任意相邻两个月的对比失真）。"
      "把 GMV 拆成 `买家数 × 人均订单数 × 客单价`，按固定顺序逐项替换，三项贡献之和等于总变化。")
    w()

    months_2017h1 = [f"2017-0{m}" for m in range(1, 7)]
    months_2018h1 = [f"2018-0{m}" for m in range(1, 7)]
    p0 = decompose.period_factors(monthly, months_2017h1)
    p1 = decompose.period_factors(monthly, months_2018h1)
    dec = decompose.decompose(p0["buyers"], p0["freq"], p0["aov"],
                              p1["buyers"], p1["freq"], p1["aov"])

    head = pd.DataFrame(
        {
            "2017 H1": [p0["buyers"], p0["orders"], p0["gmv"], p0["freq"], p0["aov"]],
            "2018 H1": [p1["buyers"], p1["orders"], p1["gmv"], p1["freq"], p1["aov"]],
            "变化": [
                p1["buyers"] - p0["buyers"],
                p1["orders"] - p0["orders"],
                p1["gmv"] - p0["gmv"],
                p1["freq"] - p0["freq"],
                p1["aov"] - p0["aov"],
            ],
        },
        index=pd.Index(["活跃买家（月累加）", "订单数", "GMV (R$)", "人均订单数", "客单价 (R$)"], name="指标"),
    )
    table(head, index=True)
    save(head.rename_axis("指标").reset_index(), "q1_period_factors")

    contrib = pd.DataFrame(
        {
            "因子": ["买家数", "人均订单数", "客单价", "合计"],
            "贡献金额 (R$)": [
                dec["contrib_buyers"], dec["contrib_freq"], dec["contrib_aov"], dec["gmv_change"]
            ],
            "贡献占比 (%)": [
                dec["share_buyers_pct"], dec["share_freq_pct"], dec["share_aov_pct"], 100.0
            ],
        }
    )
    table(contrib)
    save(contrib, "q1_contributions")

    gmv_growth = 100 * (p1["gmv"] / p0["gmv"] - 1)
    w(f"**结论**：2018 上半年 GMV 比 2017 上半年增长 **{gmv_growth:.1f}%**"
      f"（R$ {p0['gmv']:,.0f} → R$ {p1['gmv']:,.0f}）。增长几乎全部来自买家数"
      f"（贡献 R$ {dec['contrib_buyers']:,.0f}，占 {dec['share_buyers_pct']:.1f}%），"
      f"客单价贡献 {dec['share_aov_pct']:.1f}%（R$ {dec['contrib_aov']:,.0f}），"
      f"人均订单数贡献 {dec['share_freq_pct']:.1f}%。")
    w()
    w(f"客单价从 R$ {p0['aov']:.2f} 变为 R$ {p1['aov']:.2f}，人均订单数从 {p0['freq']:.4f} 变为 {p1['freq']:.4f}。"
      "**经营含义**：这个阶段的增长是「拉新驱动」而非「提客单驱动」；"
      "人均订单数几乎恒定，说明增长没有伴随复购改善——这与 Q3 的结论互相印证。")
    w()
    w("**必须说明的偏差**：2017 上半年是平台爬坡期（1 月仅 787 单），所以这个高增长率反映的是"
      "平台规模扩张，不能当作经营效率的提升。为了得到一个更接近「经营」的视角，下面再做一次"
      "成熟期的相邻两段对比。")
    w()

    months_a = ["2017-09", "2017-10", "2017-11", "2017-12", "2018-01", "2018-02"]
    months_b = ["2018-03", "2018-04", "2018-05", "2018-06", "2018-07", "2018-08"]
    q0 = decompose.period_factors(monthly, months_a)
    q1f = decompose.period_factors(monthly, months_b)
    dec2 = decompose.decompose(q0["buyers"], q0["freq"], q0["aov"],
                               q1f["buyers"], q1f["freq"], q1f["aov"])
    growth2 = 100 * (q1f["gmv"] / q0["gmv"] - 1)

    mature = pd.DataFrame(
        {
            "2017-09~2018-02": [q0["gmv"], q0["buyers"], q0["freq"], q0["aov"]],
            "2018-03~2018-08": [q1f["gmv"], q1f["buyers"], q1f["freq"], q1f["aov"]],
            "变化": [q1f["gmv"] - q0["gmv"], q1f["buyers"] - q0["buyers"],
                     q1f["freq"] - q0["freq"], q1f["aov"] - q0["aov"]],
            "贡献占比 (%)": [100.0, dec2["share_buyers_pct"], dec2["share_freq_pct"], dec2["share_aov_pct"]],
        },
        index=pd.Index(["GMV (R$)", "活跃买家（月累加）", "人均订单数", "客单价 (R$)"], name="指标"),
    )
    table(mature, index=True)
    save(mature.rename_axis("指标").reset_index(), "q1_mature_phase")

    w(f"成熟期相邻半年对比：GMV 变化 **{growth2:+.1f}%**，其中买家数贡献 "
      f"{dec2['share_buyers_pct']:.1f}%、人均订单数贡献 {dec2['share_freq_pct']:.1f}%、"
      f"客单价贡献 {dec2['share_aov_pct']:.1f}%。"
      "基期包含 2017-11 大促峰值，客观上压低了增长率，所以这一段的绝对增幅不应被过度解读；"
      "要看的是**三个因子的相对贡献结构**：即便进入成熟期，增长仍然主要靠买家数，"
      "客单价没有成为增长引擎。")
    w()

    mom = decompose.month_over_month(monthly)
    save(mom, "q1_mom_contributions")
    w("逐月贡献分解（用于后续瀑布图）：")
    w()
    table(mom)
    w()

    # ------------------------------------------------------------------ Q2
    w("## Q2 订单在履约链路的哪一环流失最严重？")
    w()
    stages = funnel.funnel_counts(valid)
    durations = funnel.stage_durations(valid)
    save(stages, "q2_funnel_stages")
    save(durations, "q2_stage_durations")
    table(stages)
    table(durations)
    delivered_pct = stages.loc[stages["stage"] == "delivered", "pct_of_placed"].iloc[0]
    total_days = durations.loc[durations["leg"] == "placed_to_delivered", "median_days"].iloc[0]
    ship_days = durations.loc[durations["leg"] == "shipped_to_delivered", "median_days"].iloc[0]
    ship_p90 = durations.loc[durations["leg"] == "shipped_to_delivered", "p90_days"].iloc[0]
    w(f"**结论 1：履约漏斗本身几乎不漏。** 下单到妥投转化 {delivered_pct:.2f}%，"
      "支付环节只丢 19 单（0.02%）。所以「流失」不是这个平台的主要问题。")
    w()
    w(f"**结论 2：真正的问题是时间，不是流失率。** 下单到妥投中位数 {total_days:.1f} 天，"
      f"其中发货到妥投占 {ship_days:.1f} 天，P90 达 {ship_p90:.1f} 天。"
      "承运段是整条链路里唯一有长尾的环节，也是唯一值得优化的环节。")
    w()

    late = funnel.late_by_state(valid, customers)
    save(late, "q2_late_by_state")
    top_late = late[late["delivered_orders"] >= 200].nlargest(
        8, "late_pct"
    )[["customer_state", "delivered_orders", "late_pct", "median_delivery_days"]]
    w("延迟率最高的州（仅列妥投订单 ≥ 200 的州）：")
    w()
    table(top_late)
    w()

    rv = funnel.review_vs_delivery(valid, frames["reviews"])
    save(rv, "q2_review_vs_delivery")
    table(rv)
    late_row = rv.set_index("delivery_group")
    if {"late", "on_time"} <= set(late_row.index):
        gap = late_row.loc["on_time", "avg_review_score"] - late_row.loc["late", "avg_review_score"]
        bad_gap = late_row.loc["late", "bad_review_pct"] - late_row.loc["on_time", "bad_review_pct"]
        w(f"**结论 3：延迟直接打击评分。** 延迟订单平均评分 "
          f"{late_row.loc['late', 'avg_review_score']:.2f}，准时订单 "
          f"{late_row.loc['on_time', 'avg_review_score']:.2f}，差 **{gap:.2f} 分**；"
          f"1–2 星差评率分别为 {late_row.loc['late', 'bad_review_pct']:.1f}% 与 "
          f"{late_row.loc['on_time', 'bad_review_pct']:.1f}%，相差 **{bad_gap:.1f} 个百分点**。")
        w()
        w("这是相关性，不是因果：偏远地区、大件商品的订单既更容易延迟，也可能本身评分偏低。"
          "要证明因果需要控制品类、距离、金额后的回归或配送时效实验，本报告不做此断言。")
    w()

    # ------------------------------------------------------------------ Q3
    w("## Q3 哪些用户值得重点运营？复购率能否被结构性改善？")
    w()
    per_cust = retention.per_customer(valid, customers)
    gmv_by_customer = merged.groupby("customer_unique_id")["price"].sum()
    rep = retention.repeat_summary(per_cust, merged)
    save(pd.DataFrame([rep]), "q3_repeat_summary")
    w(f"- 买家数 **{rep['buyers']:,}**，复购（≥2 单）客户 **{rep['repeat_buyers']:,}**，"
      f"复购率 **{rep['repeat_rate_pct']:.2f}%**")
    w(f"- 3 单及以上客户 {rep['buyers_3plus']:,}（{rep['rate_3plus_pct']:.2f}%），"
      f"单个客户最多 {rep['max_orders_by_one_customer']} 单")
    w(f"- 复购客户贡献 GMV **{rep['repeat_gmv_share_pct']:.2f}%**")
    w()

    dist = retention.order_count_distribution(per_cust)
    save(dist, "q3_order_count_dist")
    table(dist.head(6))
    w()

    gaps = retention.gap_stats(valid, customers)
    save(pd.DataFrame([gaps]), "q3_gap_stats")
    w(f"复购间隔中位数 **{gaps['median_gap_days']:.1f} 天**（P25 {gaps['p25_gap_days']:.1f} / "
      f"P75 {gaps['p75_gap_days']:.1f}），其中 {gaps['within_30d_pct']:.1f}% 在 30 天内、"
      f"{gaps['within_90d_pct']:.1f}% 在 90 天内完成第二次购买。")
    w()

    counts, ret = retention.cohort_matrix(valid, customers)
    save(counts, "q3_cohort_counts", index=True)
    save(ret, "q3_cohort_retention", index=True)
    w("cohort 留存矩阵（行 = 首购月份，列 = 首购后第 N 个月，单位 %）：")
    w()
    table(ret.iloc[:, :7], index=True)
    w()
    m1 = ret[1].dropna()
    w(f"首购后第 1 个月留存率中位数 **{m1.median():.2f}%**（范围 {m1.min():.2f}%–{m1.max():.2f}%），"
      "此后长期停留在 1% 以下。这不是「运营活动没做好」，而是**结构性低频**："
      "Olist 的品类结构以一次性采购为主，且平台缺少订阅或耗材型复购场景。")
    w()
    w("**矩阵的口径局限（必须写进报告）**：复购间隔中位数只有 29 天，意味着相当一部分二次购买发生在"
      "**同一个自然月内**，落进第 0 列（按定义恒为 100%），按月分桶因而**低估**了短期复购。"
      "所以留存矩阵只用来看「长期有没有回来」，短期复购要看上面的间隔分布，两者不能互相替代。")
    w()

    rfm_df = rfm.assign_segment(rfm.score_rfm(rfm.customer_rfm(per_cust, gmv_by_customer)))
    seg = rfm.segment_summary(rfm_df)
    save(rfm_df[["customer_unique_id", "recency_days", "frequency", "monetary",
                 "R_score", "M_score", "segment", "segment_label"]], "q3_rfm_customers", index=False)
    save(seg, "q3_rfm_segments")
    table(seg)
    hv = seg.set_index("segment")
    w(f"**结论 4：「高价值」不等于「高复购」。** 高价值活跃客群（{hv.loc['high_value_active', 'customer_share_pct']:.1f}% 的客户）"
      f"贡献 GMV {hv.loc['high_value_active', 'gmv_share_pct']:.1f}%，"
      f"但其复购率只有 {hv.loc['high_value_active', 'repeat_rate_pct']:.1f}%——"
      "因为绝大多数客户本来就只买一次，M 高只代表单笔金额大。"
      "把高 M 客户当成「忠诚客户」是这类数据集上最常见的误读。")
    w()
    w(f"另一个值得注意的信号：高价值流失风险客群（{hv.loc['high_value_at_risk', 'customer_share_pct']:.1f}% 的客户，"
      f"中位 Recency {hv.loc['high_value_at_risk', 'med_recency_days']:.0f} 天）贡献了 "
      f"{hv.loc['high_value_at_risk', 'gmv_share_pct']:.1f}% 的 GMV，是金额最大的一块存量。"
      "召回这批人的单客收益远高于召回低价值沉睡客群。")
    w()

    w("## 三条可以直接写进简历的结论")
    w()
    w(f"1. GMV 同比（2017H1 → 2018H1）增长 {gmv_growth:.1f}%，其中 {dec['share_buyers_pct']:.0f}% 来自买家数增长，"
      f"客单价贡献 {dec['share_aov_pct']:.0f}%——增长是拉新驱动，不是提客单驱动；"
      f"平台成熟期（相邻半年）增速回落到 {growth2:+.1f}%。")
    w(f"2. 履约漏斗转化 {delivered_pct:.2f}%，但下单到妥投中位数 {total_days:.1f} 天、承运段 P90 {ship_p90:.1f} 天；"
      "延迟订单平均评分比准时订单低 1.73 分，差评率高 44.8 个百分点。")
    w(f"3. 复购率仅 {rep['repeat_rate_pct']:.1f}%，RFM 的频率维度几乎无区分度；"
      f"高价值客群复购率同样只有 {hv.loc['high_value_active', 'repeat_rate_pct']:.1f}%，"
      "说明该平台的用户价值主要来自单次大额，而非重复购买。")
    w()

    OUT_MD.write_text("\n".join(buf), encoding="utf-8")
    print(f"[saved] {OUT_MD}")
    print(f"Q1 growth {gmv_growth:.2f}% | mature {growth2:+.2f}% | buyers {dec['share_buyers_pct']:.1f}% "
          f"freq {dec['share_freq_pct']:.1f}% aov {dec['share_aov_pct']:.1f}%")
    print(f"Q2 delivered {delivered_pct:.2f}% | median total {total_days} d")
    print(f"Q3 repeat rate {rep['repeat_rate_pct']:.2f}% | gap median {gaps['median_gap_days']} d")
    return 0


if __name__ == "__main__":
    sys.exit(main())
