# E-Commerce-Business-Analytics

基于巴西 Olist 电商公开数据集（9 张表 / 97,910 个有效订单 / 2017-01 至 2018-08）的经营分析项目：用 SQL + Python 拆解销售增长、履约时效与用户复购，产出可交互看板、分析图表与完整的商业分析报告。

## 分析的业务问题

| # | 问题 | 结论 |
|---|---|---|
| Q1 | 销售额变化，是用户数在变还是客单价在变？ | 增长 79%–105% 由买家数驱动，客单价未成为增长引擎 |
| Q2 | 订单在履约链路的哪一环流失最严重？ | 漏斗整体妥投率 98.26%，瓶颈在承运时效：中位 7.1 天、P90 18.9 天 |
| Q3 | 哪些用户值得重点运营？复购能否被改善？ | 复购率 3.04%，属结构性低频；高价值客群同样低复购，价值来自单次大额 |

## 关键发现

| 指标 | 数值 | 说明 |
|---|---:|---|
| 有效窗口 GMV | R$ 13,449,529.68 | 商品口径，不含运费 |
| 客单价 | R$ 137.37 | GMV / 订单数（订单粒度） |
| 同期增长（2017H1 → 2018H1） | +177.9% | 三因子分解：买家数 +105.0%，客单价 −4.0% |
| 成熟期增长（相邻半年对比） | +15.5% | 剔除爬坡期后，增长结构不变 |
| 下单 → 妥投时长 | 中位 10.21 天 | 承运段占 7.10 天 |
| 妥投延迟率 | 8.1%（峰值 21.4%） | 2018-03 每 5 单约 1 单晚于承诺日期 |
| 延迟 vs 准时订单评分 | 2.57 vs 4.29 | 差评率 54.0% vs 9.2%（相关性，非因果） |
| 复购率 | 3.04% | 复购客户贡献 GMV 5.56% |
| 高价值客群 | 40% 客户贡献 76% GMV | RFM 分层（R/M 分位数） |

完整论证过程见 [`reports/analysis_report.md`](reports/analysis_report.md)。

## 分析图表

| | |
|---|---|
| ![月度 GMV 与客单价](reports/figures/01_monthly_gmv_aov.png) | ![GMV 变化拆解](reports/figures/02_gmv_change_decomposition.png) |
| 01 月度 GMV 与客单价走势 | 02 逐月 GMV 变化的三因子贡献 |
| ![品类规模与增速](reports/figures/03_category_scale_growth.png) | ![履约漏斗](reports/figures/04_fulfilment_funnel.png) |
| 03 品类规模 × 增速 | 04 履约漏斗（下单→妥投 98.26%） |
| ![各州延迟率](reports/figures/05_state_late_rate.png) | ![cohort 留存](reports/figures/06_cohort_retention.png) |
| 05 各州妥投量与延迟率 | 06 cohort 月度留存热力图 |
| ![复购间隔](reports/figures/07_repurchase_gap.png) | ![RFM 分层](reports/figures/08_rfm_segments.png) |
| 07 复购间隔分布（中位 29 天） | 08 RFM 分层：客户占比 vs GMV 占比 |
| ![延迟与评分](reports/figures/09_late_vs_review.png) | ![订单金额分桶](reports/figures/10_order_value_buckets.png) |
| 09 延迟与准时订单的评分分布 | 10 订单金额分桶：订单占比 vs GMV 占比 |

## 交互看板

```bash
.venv/Scripts/python.exe -m streamlit run dashboard/app.py --server.port 8502
```

三个页面分别对应三个业务问题，支持按月份区间、品类、客户所在州筛选，明细数据可导出 CSV。

## 工程设计与质量控制

- **指标口径单一来源**：`docs/metrics.md` 统一定义每个指标的分子、分母与粒度，SQL 与 pandas 两条实现路径共用同一套口径。
- **双实现对账**：`scripts/04_reconcile.py` 对每个核心指标分别用 DuckDB SQL 和 pandas 计算并逐值比对，13 组检查全部一致，容差 rtol=1e-3。
- **数据验真**：9 个原始 CSV 的行数、字节数与 sha256 与 Kaggle 官方发布版逐一核对（`scripts/00_verify_dataset.py`）。
- **粒度保护**：涉及一对多关联（订单项、支付、评价、地理编码）的 join 均在代码中声明 cardinality 并断言行数不变。

## 数据处理要点

- **分析窗口**：2017-01 至 2018-08。2016 年为平台试运行期（329 单），2018-09 起为数据抽取截断（单月 16 单），两端不纳入趋势分析。
- **客户标识**：数据集中 `customer_id` 为订单级键（99,441 个），同一真实客户复购会获得新 `customer_id`；所有复购、留存、RFM 指标均基于 `customer_unique_id`（96,096 个）。
- **粒度区分**：`order_items` 为订单项粒度（112,650 行对应 98,666 个订单），GMV 在订单项粒度求和，订单数与客单价在订单粒度计算。
- **漏斗口径**：数据集不含浏览与加购行为日志，漏斗分析覆盖下单后的履约链路（下单→支付→发货→妥投），并在报告中明确标注该口径边界。

详细数据字典见 [`data/README.md`](data/README.md)。

## 目录结构

```text
E-Commerce-Business-Analytics/
├── data/
│   ├── README.md              # 数据字典、处理要点、口径约定、已知局限
│   └── raw/                   # 原始 CSV（不入库，获取方式见 data/README.md）
├── docs/
│   └── metrics.md             # 指标口径定义
├── scripts/
│   ├── 00_verify_dataset.py   # 数据完整性校验
│   ├── 01_data_quality.py     # 数据质量体检
│   ├── 02_build_duckdb.py     # 构建 DuckDB 分析库
│   ├── 03_run_sql.py          # 执行 sql/*.sql
│   ├── 04_reconcile.py        # pandas / SQL 双实现对账
│   ├── 05_analysis.py         # 三个业务问题的分析
│   ├── 06_figures.py          # 生成报告图表
│   └── 07_build_notebooks.py  # 生成并执行 walkthrough notebook
├── sql/
│   ├── 01_schema.sql          # 建表与分析视图
│   ├── 02_sales_kpis.sql      # 销售与经营指标
│   ├── 03_funnel.sql          # 履约漏斗
│   └── 04_retention_rfm.sql   # 留存、RFM、配送体验
├── src/                       # 分析模块（load / kpi / funnel / decompose / retention / rfm）
├── notebooks/                 # 4 个已执行的 walkthrough（含输出）
├── dashboard/app.py           # Streamlit 看板
├── reports/
│   ├── analysis_report.md     # 商业分析报告（主交付物）
│   ├── 01_data_quality.md     # 数据质量体检报告
│   ├── 02_reconciliation.md   # 双实现对账结果
│   ├── 03_analysis_findings.md# 三问分析明细
│   ├── figures/               # 报告图表（PNG）
│   └── tables/                # 查询结果导出（CSV，数字可追溯）
├── requirements.txt
└── README.md
```

## 复现

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

.venv/Scripts/python.exe scripts/00_verify_dataset.py   # 1. 校验数据完整性
.venv/Scripts/python.exe scripts/01_data_quality.py     # 2. 数据质量体检
.venv/Scripts/python.exe scripts/02_build_duckdb.py     # 3. 构建分析库
.venv/Scripts/python.exe scripts/04_reconcile.py        # 4. 双实现对账
.venv/Scripts/python.exe scripts/05_analysis.py         # 5. 业务问题分析
.venv/Scripts/python.exe scripts/06_figures.py          # 6. 生成图表
.venv/Scripts/python.exe scripts/07_build_notebooks.py  # 7. 重建 notebook
```

SQL 层使用 DuckDB（嵌入式，无需安装数据库服务）。原始数据获取方式见 [`data/README.md`](data/README.md)。

## 技术栈

Python 3.12 / pandas 2.2 / DuckDB 1.1 / matplotlib + seaborn / Streamlit 1.68 / Jupyter

## 数据集局限

数据集不含浏览行为日志（漏斗分析限于履约链路）、不含成本与利润（GMV 非盈利口径）、不含营销投放数据（无法做渠道归因）、评价覆盖不全（768 个订单无评价）；分析区间为单平台 2017-01 至 2018-08，结论不外推至其他市场与时点。完整清单见 [`data/README.md`](data/README.md)。
