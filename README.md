# E-Commerce-Business-Analytics

基于巴西 Olist 电商公开数据集（9 张表 / 97,910 个有效订单 / 2017-01 至 2018-08）的商业经营分析：用 SQL + Python 拆解销售增长、履约时效与用户复购，产出可交互看板、10 张分析图表与一份带结论的报告。

**这个项目不展示"我会画图"，它展示"我能把业务问题拆成可验证的指标，并说清结论的边界"。**

## 三个业务问题

| # | 问题 | 结论（一句话） |
|---|---|---|
| Q1 | 销售额变化，是用户数在变还是客单价在变？ | 增长 79%–105% 来自买家数，**客单价从未成为引擎** |
| Q2 | 订单在履约链路的哪一环流失最严重？ | 漏斗几乎不漏（98.26% 妥投），**但承运段中位 7.1 天、P90 18.9 天** |
| Q3 | 哪些用户值得重点运营？复购能否被改善？ | 复购率 3.04% 是**结构性低频**，高价值 ≠ 高复购 |

## 关键发现

| 指标 | 数值 | 说明 |
|---|---:|---|
| 有效窗口 GMV | R$ 13,449,529.68 | 商品口径，不含运费 |
| 客单价 | R$ 137.37 | 分母是订单数，不是商品项行数 |
| 同期增长（2017H1 → 2018H1） | +177.9% | 买家数贡献 105.0%，客单价 −4.0% |
| 成熟期增长（相邻半年） | +15.5% | 剔除爬坡期后，结构仍是拉新驱动 |
| 下单 → 妥投 | 中位 10.21 天 | 承运段占 7.10 天，P90 18.91 天 |
| 延迟率 | 8.1%（峰值 21.4%） | 2018-03 每 5 单就有 1 单迟到 |
| 延迟订单评分 | 2.57 vs 4.29 | 差评率 54.0% vs 9.2% |
| 复购率 | 3.04% | 复购客户只贡献 5.56% GMV |
| 高价值客群 | 40% 客户 / 76% GMV | 但其复购率也只有 5.5%–6.1% |

完整论证见 [`reports/analysis_report.md`](reports/analysis_report.md)。

## 图表

10 张图全部对应具体结论，不是配图。点击查看：

| | |
|---|---|
| ![月度 GMV 与客单价](reports/figures/01_monthly_gmv_aov.png) | ![GMV 变化拆解](reports/figures/02_gmv_change_decomposition.png) |
| 01 规模在涨，客单价没有趋势 | 02 买家数几乎决定每次涨跌 |
| ![品类规模与增速](reports/figures/03_category_scale_growth.png) | ![履约漏斗](reports/figures/04_fulfilment_funnel.png) |
| 03 大盘 +178%，长尾离散度极大 | 04 漏斗只漏 1.74% |
| ![各州延迟率](reports/figures/05_state_late_rate.png) | ![cohort 留存](reports/figures/06_cohort_retention.png) |
| 05 东北部高延迟，RJ 是高单量 | 06 次月留存 0.5%，结构性低频 |
| ![复购间隔](reports/figures/07_repurchase_gap.png) | ![RFM 分层](reports/figures/08_rfm_segments.png) |
| 07 中位 29 天，过 90 天基本不回来 | 08 40% 客户贡献 76% GMV |
| ![延迟与评分](reports/figures/09_late_vs_review.png) | ![订单金额分桶](reports/figures/10_order_value_buckets.png) |
| 09 延迟订单 46% 是 1 星 | 10 30% 小单只贡献 7% GMV |

## 看板

```bash
.venv/Scripts/python.exe -m streamlit run dashboard/app.py --server.port 8502
```

三个标签页分别对应三个业务问题，侧栏支持月份区间 / 品类 / 州筛选，KPI 卡带迷你趋势线，明细表可下载 CSV。看板用 Streamlit 1.68 的 `st.echarts_chart`，只配主题、不写 CSS。

已用 `stcore/agent` API 做过端到端验证：首屏 `ready`、7 个图表渲染、KPI 与报告数字一致、筛选交互正确、空结果不崩。

## 目录结构

```text
E-Commerce-Business-Analytics/
├── data/
│   ├── README.md              # 数据字典、五个数据坑、口径约定、已知局限
│   └── raw/                   # 9 个原始 CSV（不提交）
├── docs/
│   └── metrics.md             # 指标口径契约：分子/分母/粒度/来源
├── scripts/
│   ├── 00_verify_dataset.py   # 数据完整性校验（行数 + 字节数 + sha256）
│   ├── 01_data_quality.py     # 数据质量体检 → reports/01_data_quality.md
│   ├── 02_build_duckdb.py     # 从 CSV 重建 DuckDB 分析库
│   ├── 03_run_sql.py          # 执行 sql/*.sql 并打印/导出
│   ├── 04_reconcile.py        # pandas 与 SQL 对账（不一致即失败）
│   ├── 05_analysis.py         # 三个业务问题 → reports/03_analysis_findings.md
│   ├── 06_figures.py          # 10 张报告图表
│   └── 07_build_notebooks.py  # 生成并执行 4 个 walkthrough notebook
├── sql/
│   ├── 01_schema.sql          # 建表 + 窗口/有效订单视图
│   ├── 02_sales_kpis.sql      # 6 组经营查询
│   ├── 03_funnel.sql          # 3 组履约漏斗查询
│   └── 04_retention_rfm.sql   # 6 组留存/RFM/配送体验查询
├── src/
│   ├── load.py                # 统一加载层（窗口、有效订单、粒度断言）
│   ├── kpi.py                 # 经营指标
│   ├── funnel.py              # 履约漏斗 + 延迟分析
│   ├── decompose.py           # 三因子连环替代
│   ├── retention.py           # 复购、cohort、复购间隔
│   ├── rfm.py                 # RFM 打分与分层
│   └── sql.py                 # SQL 文件解析与执行
├── notebooks/                 # 4 个已执行的 walkthrough（含输出）
├── dashboard/app.py           # Streamlit 看板
├── .streamlit/config.toml     # 主题
├── reports/
│   ├── 01_data_quality.md     # 数据体检
│   ├── 02_reconciliation.md   # 对账结果（13/13 PASS）
│   ├── 03_analysis_findings.md# 三问分析明细
│   ├── analysis_report.md     # 商业分析报告（主交付物）
│   ├── figures/               # 10 张图
│   └── tables/                # 每条查询导出的 CSV（数字可追溯）
├── requirements.txt
└── README.md
```

## 数据

详见 [`data/README.md`](data/README.md)。三个致命细节：

- **有效窗口是 2017-01 至 2018-08**。2016 年是爬坡期（329 单），2018-09 之后是抽取截断（16 单 / 4 单）。画进趋势图会得出"销售额断崖下跌"的假结论。
- **`customer_id` 是订单级键**，99,441 个 `customer_id` 只对应 96,096 个真实客户。用错键，复购率必然接近 0%。
- **订单项粒度 ≠ 订单粒度**，112,650 个商品项只对应 98,666 个订单，直接按行数算订单数会高估 13.3%。

数据完整性：9 个文件的行数与字节数与 Kaggle 官方版逐一吻合，sha256 见 `scripts/00_verify_output.txt`。原始数据不入库（126 MB + 第三方授权），获取方式见 `data/README.md`。

## 复现

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

.venv/Scripts/python.exe scripts/00_verify_dataset.py   # 1. 校验数据
.venv/Scripts/python.exe scripts/01_data_quality.py     # 2. 数据体检
.venv/Scripts/python.exe scripts/02_build_duckdb.py     # 3. 建分析库
.venv/Scripts/python.exe scripts/03_run_sql.py sql/02_sales_kpis.sql  # 4. 跑 SQL
.venv/Scripts/python.exe scripts/04_reconcile.py        # 5. 对账（13/13）
.venv/Scripts/python.exe scripts/05_analysis.py         # 6. 三个业务问题
.venv/Scripts/python.exe scripts/06_figures.py          # 7. 10 张图
.venv/Scripts/python.exe scripts/07_build_notebooks.py  # 8. 重建并执行 notebook
```

SQL 用 DuckDB（嵌入式，无需数据库服务），`clone` 之后按上面八步即可复现全部数字。

## 技术栈

Python 3.12 / pandas 2.2 / DuckDB 1.1 / matplotlib + seaborn / Streamlit 1.68（ECharts）/ Jupyter

## 面试问答预案

<details>
<summary><b>1. 复购率只有 3%，是不是算错了？</b></summary>

不是。这个数据集最容易踩的坑是 `customer_id`：99,441 个 `customer_id` 对应 96,096 个真实人，同一个人第二次下单会拿到新的 `customer_id`。用它算复购率会接近 0%。本项目的复购、cohort、RFM 全部基于 `customer_unique_id`，得到 3.04%。这个水平与 Olist 的公开研究一致，原因是品类结构（家居、礼品、运动户外）以一次性采购为主。
</details>

<details>
<summary><b>2. 延迟和差评是因果关系吗？</b></summary>

不是，报告里明确写的是相关。混杂因素至少有：偏远地区（AL/MA 本身物流慢且消费结构不同）、大件商品（体积重量影响配送且期望值不同）、促销高峰期（2017-11 单量 +63%，延迟率跳到 14.3%）。要升级为因果，需要一个准自然实验（承运商切换、分仓上线）做双重差分，或控制品类/距离/金额/时段的回归。我把这个写进了"下一步"，而不是硬下结论。
</details>

<details>
<summary><b>3. 为什么用 DuckDB 而不是 MySQL？</b></summary>

可复现性。MySQL 需要装服务、建库、导数据，别人 clone 之后大概率跑不起来；DuckDB 是嵌入式单文件，`pip install` 之后一条命令就能重建。而且 SQL 语法基本可移植——真要上 MySQL，改 `read_csv` 为建表语句即可，分析逻辑（窗口函数、`COUNT(DISTINCT)`、`quantile_cont`）都在标准 SQL 范围内。
</details>

<details>
<summary><b>4. 为什么把分析窗口截断在 2018-08？</b></summary>

因为两端都是残的。2016-09 只有 4 单、2016-10 有 324 单（试运行期），2018-09 只剩 16 单、2018-10 只剩 4 单（数据抽取截断）。如果不截断，2018 年 9 月的趋势图会显示"销售额断崖式下跌 99%"，而那是管道问题，不是业务问题。
</details>

<details>
<summary><b>5. 三因子分解的顺序会不会影响结论？</b></summary>

会，这是连环替代法的已知局限：交互项必须归到某个因子上，换顺序单项贡献就会变。我的处理是三点：固定顺序（买家数 → 频次 → 客单价）并写进文档；代码里断言三项之和等于总变化（不闭合就是 bug）；结论只用于方向判断，不宣称精确的因果贡献。另外补了成熟期对比，避免被"爬坡期高增长"误导。
</details>

<details>
<summary><b>6. RFM 为什么不用 F？</b></summary>

因为 F 在这份数据里几乎恒为 1（96.96% 的客户只买一次）。强行做五分位，等于把 2,640 个"买两次"的人切成五档，制造出五个没有业务含义的组。所以分层只用 R 和 M，F 单独作为"是否复购"标记报告。宁可承认维度退化，也不做看起来完整的分层。
</details>

<details>
<summary><b>7. 如果让你提升 GMV，你先做哪三件事？</b></summary>

按证据强度排序：① 承运时效改造，优先 RJ（延迟率 13.5% × 12,310 单，绝对延迟量第一），因为延迟直接对应 54% 的差评率，而差评影响复购与转化；② 高价值流失风险客群召回（23.4% 客户贡献 44.6% GMV，中位 Recency 312 天）；③ 免运费门槛把 30% 的低客单订单往上推（<R$50 的订单占 29.8% 但只贡献 6.9% GMV）。三件事都应该先做 A/B，不直接全量。
</details>

<details>
<summary><b>8. 你怎么保证这些数字是对的？</b></summary>

四道关卡：① 数据验真——9 个文件的行数、字节数、sha256 与 Kaggle 官方版逐一对照；② 粒度断言——join `order_items` 后行数必须等于商品项数，否则直接抛异常；③ 双实现对账——同一指标用 DuckDB SQL 和 pandas 各算一遍，13 组检查全过（这一步真实抓出了三个 bug，包括 94,703 vs 94,707 的买家数口径分叉）；④ 可追溯——报告里每张表都对应 `reports/tables/*.csv`。
</details>

## 已知局限

无浏览日志（做不了真实转化漏斗）、无成本与利润（GMV ≠ 利润）、无营销投放（做不了渠道归因）、无库存记录、评价覆盖不全（768 单无评价）、单平台单时段（2017-01~2018-08）结论不可外推。完整清单见 [`data/README.md`](data/README.md) 第 7 节。

## 项目状态

| 批次 | 内容 | 状态 |
|---|---|---|
| 0 | 环境、数据落地、完整性校验 | ✅ 9/9 |
| 1 | 数据字典 + 质量体检 | ✅ `reports/01_data_quality.md` |
| 2 | 指标口径 + SQL 层 | ✅ 15 条查询，对账 13/13 |
| 3 | 三个业务问题分析 | ✅ `reports/03_analysis_findings.md` |
| 4 | 图表 + 看板 | ✅ 10 图 + 三标签页看板 |
| 5 | 报告 + notebook + README | ✅ 本文件 |
