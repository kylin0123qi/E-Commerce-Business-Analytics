"""Batch 5 - build the four walkthrough notebooks and execute them.

The notebooks are thin narratives over `src/`: every number comes from the same
modules the scripts and the dashboard use, so a reader can run a cell and compare
it with the report. They are generated here rather than hand-written so the
content stays in sync with the code, then executed with nbconvert so the outputs
(and any error) are stored in the .ipynb on GitHub.

Run:
    .venv\\Scripts\\python.exe scripts\\07_build_notebooks.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"

HEADER = """\
import sys
from pathlib import Path

import pandas as pd

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 40)

from src import load  # noqa: E402

frames = load.load_all()
orders = frames["orders"]
customers = frames["customers"]
merged = load.joined_orders_items(orders, frames["items"], customers)
valid = load.valid_window_orders(orders)
print(f"orders={len(orders):,}  valid window orders={len(valid):,}  item rows={len(merged):,}")
"""

NOTEBOOKS: list[dict] = [
    {
        "file": "01_data_quality.ipynb",
        "cells": [
            ("md", "# 01 数据质量与口径\n\n"
                   "先证明数据是干净的、边界是清楚的，再谈结论。本 notebook 对应 "
                   "`reports/01_data_quality.md`，只做体检，不做分析。"),
            ("code", HEADER),
            ("md", "## 1. 九张表的规模与粒度\n\n"
                   "注意 `order_items` 的行数（112,650）大于订单数（99,441）：订单项粒度不等于订单粒度。"),
            ("code", """sizes = pd.DataFrame({
    "table": ["orders", "order_items", "customers", "payments", "reviews", "products", "sellers"],
    "rows": [len(frames[k]) for k in ["orders", "items", "customers", "payments", "reviews", "products", "sellers"]],
})
sizes["grain"] = ["订单", "订单项", "customer_id（订单级）", "支付记录", "评价", "商品", "卖家"]
sizes"""),
            ("md", "## 2. 三个会直接算错指标的地方"),
            ("code", """print("customer_id 唯一值:", customers["customer_id"].nunique())
print("customer_unique_id 唯一值:", customers["customer_unique_id"].nunique())
print("平均每个真实客户下单数:", round(len(orders) / customers["customer_unique_id"].nunique(), 4))
print("order_items 行数:", len(frames["items"]), "-> 去重订单:", frames["items"]["order_id"].nunique())"""),
            ("md", "## 3. 时间边界\n\n"
                   "2016 年是爬坡期，2018-09 之后是抽取截断。用全量数据画趋势会得到假的暴跌。"),
            ("code", """by_month = orders.groupby("month").size()
pd.DataFrame({"orders": by_month,
              "in_window": [m >= "2017-01" and m <= "2018-08" for m in by_month.index]}).tail(6)"""),
            ("md", "## 4. 关键字段缺失情况"),
            ("code", """na = orders[["approved_ts", "carrier_ts", "delivered_ts"]].isna().mean().mul(100).round(2)
na.to_frame("null_%").T"""),
        ],
    },
    {
        "file": "02_sales_overview.ipynb",
        "cells": [
            ("md", "# 02 销售经营概览与 GMV 拆解\n\n"
                   "对应 `reports/03_analysis_findings.md` 的 Q1：销售额的变化，是用户数在变，还是客单价在变？"),
            ("code", HEADER),
            ("code", """from src import kpi

total = kpi.total_kpis(merged)
pd.Series(total).to_frame("value")"""),
            ("md", "## 月度经营指标"),
            ("code", """monthly = kpi.monthly_kpis(merged)
monthly[["month", "orders", "buyers", "gmv", "aov", "gmv_mom_pct"]].head(8)"""),
            ("md", "## 同期对比 + 三因子连环替代\n\n"
                   "2017H1 是平台爬坡期，所以高增长率不等于经营效率提升；成熟期对比见报告。"),
            ("code", """from src import decompose

h1_2017 = [f"2017-0{m}" for m in range(1, 7)]
h1_2018 = [f"2018-0{m}" for m in range(1, 7)]
p0 = decompose.period_factors(monthly, h1_2017)
p1 = decompose.period_factors(monthly, h1_2018)
dec = decompose.decompose(p0["buyers"], p0["freq"], p0["aov"],
                          p1["buyers"], p1["freq"], p1["aov"])
print(f"GMV: {p0['gmv']:,.0f} -> {p1['gmv']:,.0f}  ({100*(p1['gmv']/p0['gmv']-1):.1f}%)")
print(f"买家数贡献 {dec['share_buyers_pct']:.1f}% | 人均订单数 {dec['share_freq_pct']:.1f}% | 客单价 {dec['share_aov_pct']:.1f}%")
assert abs(dec["contrib_buyers"] + dec["contrib_freq"] + dec["contrib_aov"] - dec["gmv_change"]) < 1e-6
print("分解闭合检查通过")"""),
            ("md", "## 品类贡献"),
            ("code", """cat = kpi.category_kpis(merged, frames["products"], frames["categories"])
cat.head(10)"""),
        ],
    },
    {
        "file": "03_funnel.ipynb",
        "cells": [
            ("md", "# 03 履约漏斗与配送体验\n\n"
                   "Olist 没有浏览日志，这是**履约漏斗**（下单→支付→发货→妥投），不是浏览转化漏斗。"),
            ("code", HEADER),
            ("code", """from src import funnel

stages = funnel.funnel_counts(valid)
stages"""),
            ("md", "漏斗几乎不漏，但每一段要花多久才是问题。"),
            ("code", """funnel.stage_durations(valid)"""),
            ("md", "## 月度妥投与延迟"),
            ("code", """funnel.monthly_completion(orders).tail(8)"""),
            ("md", "## 延迟对评分的影响\n\n相关性，不是因果：偏远地区、大件商品既更容易延迟，也可能本身评分偏低。"),
            ("code", """funnel.review_vs_delivery(valid, frames["reviews"])"""),
        ],
    },
    {
        "file": "04_retention_rfm.ipynb",
        "cells": [
            ("md", "# 04 复购、cohort 与 RFM\n\n"
                   "全部基于 `customer_unique_id`。用 `customer_id` 算复购率会得到接近 0% 的假结论。"),
            ("code", HEADER),
            ("code", """from src import retention, rfm

per_cust = retention.per_customer(valid, customers)
rep = retention.repeat_summary(per_cust, merged)
pd.Series(rep).to_frame("value")"""),
            ("md", "## cohort 留存\n\n"
                   "按月分桶会低估短期复购（复购间隔中位数只有 29 天，很多人当月就回来了），"
                   "所以下面同时看间隔分布。"),
            ("code", """counts, ret = retention.cohort_matrix(valid, customers)
ret.iloc[:8, :6].round(2)"""),
            ("code", """retention.gap_stats(valid, customers)"""),
            ("md", "## RFM 分层\n\n"
                   "F 维度几乎恒为 1，强行五分只会制造噪声，因此分层只用 R 与 M。"),
            ("code", """gmv_by_customer = merged.groupby("customer_unique_id")["price"].sum()
rfm_df = rfm.assign_segment(rfm.score_rfm(rfm.customer_rfm(per_cust, gmv_by_customer)))
rfm.segment_summary(rfm_df)"""),
            ("md", "## 结论\n\n"
                   "高价值 ≠ 高复购：高价值活跃客群贡献三成 GMV，但复购率只有 6%。"
                   "这个平台的用户价值主要来自单次大额，不是重复购买。"),
        ],
    },
]


def build() -> list[Path]:
    NB_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for spec in NOTEBOOKS:
        nb = nbf.v4.new_notebook()
        nb.cells = [
            nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src)
            for kind, src in spec["cells"]
        ]
        nb.metadata["kernelspec"] = {
            "name": "olist-py",
            "display_name": "Python (olist venv)",
            "language": "python",
        }
        path = NB_DIR / spec["file"]
        nbf.write(nb, str(path))
        paths.append(path)
        print(f"[nb] wrote {path.name} ({len(nb.cells)} cells)")
    return paths


def execute(paths: list[Path]) -> None:
    for path in paths:
        print(f"[exec] {path.name} …")
        subprocess.run(
            [
                sys.executable, "-m", "nbconvert",
                "--to", "notebook", "--execute", "--inplace",
                "--ExecutePreprocessor.timeout=600",
                "--ExecutePreprocessor.kernel_name=olist-py",
                str(path),
            ],
            check=True,
            cwd=ROOT,
        )


def verify(paths: list[Path]) -> int:
    """Fail if any code cell produced no output or produced an error output."""
    bad = 0
    for path in paths:
        nb = nbf.read(str(path), as_version=4)
        code_cells = [c for c in nb.cells if c.cell_type == "code"]
        outputs = [o for c in code_cells for o in c.get("outputs", [])]
        errors = [o for o in outputs if o.get("output_type") == "error"]
        empty = [c for c in code_cells if not c.get("outputs")]
        print(f"  {path.name}: {len(code_cells)} code cells, {len(outputs)} outputs, "
              f"{len(errors)} errors, {len(empty)} empty")
        bad += len(errors) + len(empty)
    return bad


if __name__ == "__main__":
    paths = build()
    execute(paths)
    problems = verify(paths)
    if problems:
        print(f"[FAIL] {problems} cell(s) produced no output or raised")
        sys.exit(1)
    print("[ok] four notebooks executed with stored outputs")
