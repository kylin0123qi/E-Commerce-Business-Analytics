# E-Commerce-Business-Analytics

基于巴西 Olist 电商公开数据集（9 张表 / 99,092 个有效订单 / 2017-01 至 2018-08）的商业经营分析项目：用 SQL + Python 拆解销售变化、履约漏斗与用户留存，输出可交互看板与带结论的分析报告。

> 状态：**建设中**。已完成数据接入与质量体检（批次 0–1），分析、看板与报告在后续批次产出。当前进度见文末 [项目状态](#项目状态)。

## 这个项目回答什么

不是"画一堆图"，而是回答三个具体的经营问题，并给出可追溯的证据链：

1. **销售额变化，是用户数在变，还是客单价在变？**
   把 GMV 拆成「活跃买家数 × 人均订单数 × 客单价」，用连环替代法量化各自贡献，判断该补拉新还是补客单价。

2. **订单在履约链路的哪一环流失最严重？**
   下单 → 支付 → 发货 → 妥投，逐环节算转化率与停留时长。
   *口径说明：Olist 无浏览/加购日志，本项目做的是履约漏斗，不是浏览转化漏斗。*

3. **哪些用户值得重点运营？复购率能否被结构性改善？**
   用 `customer_unique_id` 算 cohort 留存与 RFM 分层，检验"高价值客户 = 高复购客户"这个直觉是否成立。

## 目录结构

```text
E-Commerce-Business-Analytics/
├── data/
│   ├── README.md              # 数据字典、五个数据坑、口径约定、已知局限
│   └── raw/                   # 9 个原始 CSV（不提交，见 data/README.md 第 2 节）
├── docs/
│   └── metrics.md             # 指标口径契约：每个指标的分子/分母/粒度/来源
├── scripts/
│   ├── 00_verify_dataset.py   # 数据完整性校验（行数 + 字节数 + sha256）
│   ├── 01_data_quality.py     # 数据质量体检 → reports/01_data_quality.md
│   ├── 02_build_duckdb.py     # 从 CSV 重建 DuckDB 分析库
│   ├── 03_run_sql.py          # 执行 sql/*.sql 并打印/导出结果
│   ├── 04_reconcile.py        # pandas 与 SQL 对账，不一致即失败
│   ├── 05_analysis.py         # 三个业务问题 → reports/03_analysis_findings.md
│   └── 06_figures.py          # 10 张报告图表 → reports/figures/
├── sql/
│   ├── 01_schema.sql          # 建表 + 窗口/有效订单视图
│   ├── 02_sales_kpis.sql      # 6 组销售与经营查询
│   ├── 03_funnel.sql          # 3 组履约漏斗查询
│   └── 04_retention_rfm.sql   # 6 组留存、RFM、配送体验查询
├── src/
│   ├── load.py                # 统一加载层（窗口、有效订单、粒度断言）
│   ├── kpi.py                 # 经营指标
│   ├── funnel.py              # 履约漏斗 + 延迟分析
│   ├── decompose.py           # GMV 三因子连环替代
│   ├── retention.py           # 复购、cohort 留存、复购间隔
│   ├── rfm.py                 # RFM 打分与分层
│   └── sql.py                 # SQL 文件解析与执行
├── notebooks/                 # 分析过程，按编号顺序执行
├── dashboard/
│   └── app.py                 # Streamlit 看板（三个标签页 + 侧栏筛选）
├── .streamlit/
│   └── config.toml            # 主题配置（不写 CSS）
├── reports/
│   ├── 01_data_quality.md     # 数据质量体检报告
│   ├── 02_reconciliation.md   # pandas / SQL 对账结果（13/13 PASS）
│   ├── 03_analysis_findings.md# 三个业务问题的分析结果
│   ├── figures/               # 10 张报告图表（PNG，150 dpi）
│   ├── tables/                # 每条查询/分析导出的 CSV（数字可追溯）
│   └── analysis_report.md     # 商业分析报告（待产出）
├── requirements.txt
└── README.md
```

## 数据

详见 [`data/README.md`](data/README.md)。三个关键事实先放在这里：

- **有效窗口是 2017-01 至 2018-08**。2016 年只有零星试运行订单，2018-09 之后是数据抽取截断（只剩 16 单和 4 单），画进趋势图会得出"销售额断崖下跌"的假结论。
- **`customer_id` 是订单级键**，99,441 个 `customer_id` 只对应 96,096 个真实客户（`customer_unique_id`）。用错键，复购率必然接近 0%。
- **订单项粒度 ≠ 订单粒度**，112,650 个商品项只对应 98,666 个订单，直接按行数算订单数会高估 13.3%。

数据完整性已校验：9 个文件的行数与字节数与 Kaggle 官方发布版逐一吻合，sha256 见 `scripts/00_verify_output.txt`。

## 复现

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# source .venv/bin/activate && pip install -r requirements.txt  # macOS / Linux

.venv/Scripts/python.exe scripts/00_verify_dataset.py    # 1. 校验数据完整性
.venv/Scripts/python.exe scripts/01_data_quality.py      # 2. 质量体检
.venv/Scripts/python.exe scripts/02_build_duckdb.py      # 3. 建分析库 data/processed/olist.duckdb
.venv/Scripts/python.exe scripts/03_run_sql.py sql/02_sales_kpis.sql    # 4. 跑 SQL
.venv/Scripts/python.exe scripts/04_reconcile.py         # 5. pandas/SQL 对账（必须 13/13 PASS）
.venv/Scripts/python.exe scripts/05_analysis.py          # 6. 三个业务问题分析
.venv/Scripts/python.exe scripts/06_figures.py           # 7. 生成 10 张图表
```

SQL 层用 DuckDB（嵌入式），不需要安装数据库服务，`clone` 之后按上面五步即可复现全部数字。数据放置方式（Kaggle 需登录，或用镜像 + 校验脚本验证真伪）见 [`data/README.md`](data/README.md) 第 2 节。

看板启动（端口固定 8502 以避开项目 1 的 8501）：

```bash
.venv/Scripts/python.exe -m streamlit run dashboard/app.py --server.port 8502
```

## 技术栈

Python 3.12 / pandas / DuckDB（嵌入式 SQL，无需数据库服务）/ matplotlib / seaborn / Streamlit / Jupyter

## 项目状态

| 批次 | 内容 | 状态 |
|---|---|---|
| 0 | 环境、数据落地、完整性校验 | ✅ 9/9 文件通过 |
| 1 | 数据字典 + 质量体检 | ✅ `reports/01_data_quality.md` |
| 2 | 指标口径 + SQL 层 | ✅ 6+3 条查询，`docs/metrics.md`，对账 13/13 PASS |
| 3 | 三个业务问题分析 | ✅ `reports/03_analysis_findings.md`、6 组留存查询 |
| 4 | 图表 + Streamlit 看板 | ✅ 10 张图、三标签页看板（已用 agent API 验证） |
| 4 | 图表 + Streamlit 看板 | ⬜ |
| 5 | 分析报告 + README 终稿 | ⬜ |

## 已知局限

无浏览日志（做不了真实转化漏斗）、无成本与利润（GMV ≠ 利润）、无营销投放（做不了渠道归因）、无库存记录、评价覆盖不全（768 个订单无评价）、单平台单时段结论不可外推。完整清单见 [`data/README.md`](data/README.md) 第 7 节。
