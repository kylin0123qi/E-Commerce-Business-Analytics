# 数据集说明（data/）

## 1. 来源与版本

| 项 | 内容 |
|---|---|
| 数据集 | Brazilian E-Commerce Public Dataset by Olist |
| 原始地址 | https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce |
| 本仓库快照 | 9 个 CSV，合计 1,550,922 行 / 126.2 MB |
| 完整性校验 | `python scripts/00_verify_dataset.py`，行数与字节数逐一对照 Kaggle 官方发布版，9/9 通过；每个文件的 sha256 前 16 位见 `scripts/00_verify_output.txt` |
| 时间范围 | 下单时间 2016-09-04 至 2018-10-17 |

**为什么不把 CSV 提交到仓库**：126 MB 超过 GitHub 建议上限，且属于第三方数据。复现方式见第 5 节。

## 2. 获取方式

Kaggle 需要登录，无法脚本直连下载（未授权访问返回 404）。二选一：

**方式 A（推荐）**：登录 Kaggle，下载 `brazilian-ecommerce.zip`，解压后把 9 个 CSV 直接放进 `data/raw/`，然后运行：

```bash
.venv/Scripts/python.exe scripts/00_verify_dataset.py
```

**方式 B（本仓库实际采用）**：从公开镜像 `huggingface.co/datasets/bulutttt/olist-raw-data` 取同名文件。镜像可能与 Kaggle 原版有差异，因此**必须**跑上面的校验脚本：行数或字节数对不上就说明拿到的不是原版，后续所有结论都不作数。

## 3. 九张表

| 文件 | 行数 | 粒度 | 主键 / 关联 |
|---|---:|---|---|
| `olist_orders_dataset.csv` | 99,441 | 1 行 = 1 订单 | `order_id`；`customer_id` → customers |
| `olist_order_items_dataset.csv` | 112,650 | 1 行 = 1 订单内商品项 | `(order_id, order_item_id)`；`product_id`、`seller_id` |
| `olist_order_payments_dataset.csv` | 103,886 | 1 行 = 1 支付记录 | `(order_id, payment_sequential)` |
| `olist_order_reviews_dataset.csv` | 99,224 | 1 行 = 1 评价 | `(review_id, order_id)` |
| `olist_customers_dataset.csv` | 99,441 | 1 行 = 1 `customer_id` | `customer_id` → orders |
| `olist_products_dataset.csv` | 32,951 | 1 行 = 1 商品 | `product_id` |
| `olist_sellers_dataset.csv` | 3,095 | 1 行 = 1 卖家 | `seller_id` |
| `olist_geolocation_dataset.csv` | 1,000,163 | 1 行 = 1 邮编观测点 | `(zip_prefix, lat, lng)` |
| `product_category_name_translation.csv` | 71 | 1 行 = 1 品类 | `product_category_name` |

外键完整性已实测：`order_items / payments / reviews → orders`、`orders → customers`、`items → products / sellers` 的孤儿记录均为 **0**。唯一缺口是 2 个品类没有英文译名（`pc_gamer`、`portateis_cozinha_e_preparadores_de_alimentos`）——保留葡萄牙语原名，不做猜测性翻译。

## 4. 五个必须记住的坑（全部经过实测，不是经验之谈）

### 4.1 `customer_id` 不是客户，是订单级键

- 99,441 行 customers，`customer_id` 唯一值 **99,441**（一人一单式编码）
- `customer_unique_id` 唯一值只有 **96,096**
- 平均每个真实客户 **1.035** 单

**后果**：用 `customer_id` 算复购率，得到的必然接近 0%，因为同一个人第二次下单会换一个 `customer_id`。所有复购率、留存、cohort、RFM **只能**用 `customer_unique_id`。这一条是本项目最容易被面试官抓的点。

### 4.2 订单项粒度 ≠ 订单粒度

- order_items 112,650 行，只对应 **98,666** 个订单
- 每单平均 1.14 个商品项，最多 21 个
- 直接把 orders 与 order_items 连接后按行数计订单数，会高估 **13.3%**
- 另有 **775 个订单在 order_items 里没有任何记录**（其中 603 单 unavailable、164 单 canceled），这部分订单天然没有金额，做 GMV 时会被内连接自动丢掉——必须显式说明是"按有商品的订单口径统计"，而不是假装全量都算进去了

**后果**：客单价（AOV）的分母必须是订单数，不是商品项行数；GMV 在订单项粒度求和才对（因为一个订单多个商品项各有价格）。两种粒度在代码里都要显式注明。

### 4.3 没有浏览 / 加购数据

数据集从"下单"开始，没有 page view、cart、session。所以本项目做的是**订单履约漏斗**（下单 → 支付 → 发货 → 妥投），不是"浏览 → 加购 → 下单"的电商转化漏斗。报告里必须明确写这一点，否则等同于编造数据。

### 4.4 时间区间两端都是残的

| 区间 | 订单数 | 处理 |
|---|---:|---|
| 2016-09 | 4 | 排除（试运行期） |
| 2016-10 | 324 | 排除（试运行期，仅 1 个月） |
| 2016-12 | 1 | 排除 |
| 2017-01 ~ 2018-08 | 99,092 | **有效分析窗口** |
| 2018-09 | 16 | 排除（数据抽取截断） |
| 2018-10 | 4 | 排除（数据抽取截断） |

2018-09 只剩 16 单、2018-10 只剩 4 单，是**数据管道截断**，不是业务崩塌。若把这两个月画进趋势图，会得出"2018 年 9 月销售额断崖式下跌"的错误结论——这是本项目最典型的假阳性陷阱。

**统一口径**：所有趋势、同比、cohort 分析使用 `2017-01-01 <= order_purchase_timestamp < 2018-09-01`。

### 4.5 join 会静默放大行数

| 表 | 一对多情况 | 直接 join 的后果 |
|---|---|---|
| geolocation | 19,015 个邮编前缀，平均 52.6 行/前缀，最多 1,146 行；另有 280,009 行完全重复的 `(zip,lat,lng)` | 客户表行数放大数十倍，州级 GMV 翻倍 |
| payments | 平均 1.04 行/单，最多 29 行/单 | 订单金额被重复累加 |
| reviews | 平均 1.01 行/单，最多 3 行/单；`review_id` 有 814 个重复值（同一 review_id 对应不同 order_id） | 评价数被高估 |

**做法**：先把一对多表聚合到订单粒度（或邮编粒度），再 join 维度表，并在代码里 `assert` join 前后行数不变。

## 5. 复现步骤

```bash
# 1. 准备数据（见第 2 节），确认 9 个 CSV 在 data/raw/
# 2. 建环境
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt

# 3. 校验数据
.venv/Scripts/python.exe scripts/00_verify_dataset.py

# 4. 重跑数据质量报告（生成 reports/01_data_quality.md）
.venv/Scripts/python.exe scripts/01_data_quality.py
```

## 6. 口径约定

| 指标 | 定义 | 说明 |
|---|---|---|
| 有效订单 | `order_purchase_timestamp` 在有效窗口内，且 `order_status` ∈ {delivered, shipped, invoiced, processing, approved, created} | 排除 canceled / unavailable（未产生实际交易） |
| GMV（商品口径） | `sum(order_items.price)` | 不含运费，按订单项粒度求和 |
| 运费 | `sum(order_items.freight_value)` | 单独统计，不混入商品 GMV |
| 客单价 AOV | GMV / 订单数 | 分母是订单数，**不是**商品项行数 |
| 复购客户 | 有效窗口内 `customer_unique_id` 下单次数 ≥ 2 | 只认 `customer_unique_id` |
| 妥投时长 | `order_delivered_customer_date - order_purchase_timestamp` | 仅对 `delivered` 且日期非空的订单计算 |
| 延迟 | 实际妥投日期 > `order_estimated_delivery_date` | 实测 7,826 单，占 7.87% |

有效窗口内实测规模（供报告引用）：

| 口径 | 数值 |
|---|---:|
| 窗口内订单（全状态） | 99,092 |
| 窗口内订单（排除 canceled / unavailable） | 97,910 |
| 窗口内 GMV（商品 `price` 求和） | R$ 13,449,529.68 |

两种收入口径的交叉验证：商品项 `sum(price + freight)` = R$ 15,843,553.24，支付表 `sum(payment_value)` = R$ 16,008,872.12，差异 **1.04%**。差异来自优惠券与分期，量级合理。报告中统一使用商品项口径，并在首次出现 GMV 处注明。

## 7. 已知局限

1. **无用户行为日志**：无法做真实转化漏斗，也无法判断"流失"发生在浏览还是加购。
2. **无成本与利润数据**：所有"收入"是 GMV 口径，不等于利润，不能推导盈利能力。
3. **无营销投放数据**：无法做渠道 ROI 或归因分析。
4. **无库存与缺货记录**：`unavailable` 状态只有 609 单，无法区分缺货与下架。
5. **评价覆盖不均**：99,224 条评价对应 98,673 个订单，**768 个订单完全没有评价**；`review_comment_title` 缺失 88.3%，文本分析只能基于 41.3% 有正文的评价，存在自选择偏差。
6. **地域以邮编前缀近似**：geolocation 是观测点集合而非行政区划，州级分析需先聚合，城市名存在拼写不一致（同一城市多种写法）。
7. **单平台单时段**：仅 Olist 一个平台、2017-01 至 2018-08，结论不能外推到其他市场或当前时点。
