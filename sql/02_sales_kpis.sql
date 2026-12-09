-- Sales and operations KPIs.
-- Run: .venv/Scripts/python.exe scripts/03_run_sql.py sql/02_sales_kpis.sql
--
-- Every query repeats the same two rules instead of relying on the reader to
-- remember them:
--   * window 2017-01-01 .. 2018-08-31 (v_valid_orders);
--   * GMV = SUM(order_items.price), freight kept as a separate column.
--
-- Grain warning: joining orders to order_items makes the frame one row per item,
-- so orders and buyers must be counted with COUNT(DISTINCT ...), never COUNT(*).

-- @query: window_totals
SELECT
    COUNT(DISTINCT o.order_id)                          AS orders,
    COUNT(DISTINCT c.customer_unique_id)                AS buyers,
    COUNT(*)                                            AS items,
    ROUND(SUM(i.price), 2)                              AS gmv,
    ROUND(SUM(i.freight_value), 2)                      AS freight,
    ROUND(SUM(i.price) / COUNT(DISTINCT o.order_id), 2) AS aov,
    ROUND(COUNT(*) * 1.0 / COUNT(DISTINCT o.order_id), 4) AS units_per_order,
    ROUND(SUM(i.price) / COUNT(*), 4)                   AS avg_unit_price,
    ROUND(100.0 * SUM(i.freight_value) / SUM(i.price), 4) AS freight_ratio_pct
FROM v_valid_orders o
JOIN order_items i USING (order_id)
JOIN customers c USING (customer_id);

-- @query: monthly_kpis
WITH j AS (
    SELECT o.month, o.order_id, c.customer_unique_id, i.price, i.freight_value
    FROM v_valid_orders o
    JOIN order_items i USING (order_id)
    JOIN customers c USING (customer_id)
),
m AS (
    SELECT
        month,
        COUNT(DISTINCT order_id)                AS orders,
        COUNT(DISTINCT customer_unique_id)      AS buyers,
        COUNT(*)                                AS items,
        SUM(price)                              AS gmv_raw,
        SUM(freight_value)                      AS freight_raw
    FROM j
    GROUP BY month
)
SELECT
    month,
    orders,
    buyers,
    items,
    ROUND(gmv_raw, 2)                                   AS gmv,
    ROUND(freight_raw, 2)                               AS freight,
    ROUND(gmv_raw / orders, 2)                          AS aov,
    ROUND(items * 1.0 / orders, 4)                      AS units_per_order,
    ROUND(gmv_raw / items, 4)                           AS avg_unit_price,
    ROUND(100.0 * freight_raw / gmv_raw, 4)             AS freight_ratio_pct,
    ROUND(100.0 * (gmv_raw / LAG(gmv_raw) OVER (ORDER BY month) - 1), 4)       AS gmv_mom_pct,
    ROUND(100.0 * (orders * 1.0 / LAG(orders) OVER (ORDER BY month) - 1), 4)   AS orders_mom_pct,
    ROUND(100.0 * ((gmv_raw / orders) / (LAG(gmv_raw / orders) OVER (ORDER BY month)) - 1), 4) AS aov_mom_pct
FROM m
ORDER BY month;

-- @query: status_mix
SELECT
    status,
    COUNT(*)                                        AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct
FROM v_window_orders
GROUP BY status
ORDER BY orders DESC;

-- @query: category_kpis
SELECT
    COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS category,
    COUNT(DISTINCT i.order_id)  AS orders,
    COUNT(*)                    AS items,
    ROUND(SUM(i.price), 2)      AS gmv,
    ROUND(SUM(i.price) / COUNT(DISTINCT i.order_id), 2) AS aov,
    ROUND(100.0 * SUM(i.price) / SUM(SUM(i.price)) OVER (), 4) AS share_pct
FROM v_valid_orders o
JOIN order_items i USING (order_id)
JOIN products p USING (product_id)
LEFT JOIN categories t ON t.product_category_name = p.product_category_name
GROUP BY 1
ORDER BY gmv DESC;

-- @query: payment_mix
-- One row per order: the payment table is one-to-many (up to 29 rows per order),
-- so payment_value is summed per order first, then aggregated.
WITH per_order AS (
    SELECT
        p.order_id,
        SUM(p.payment_value)        AS paid_value,
        MAX(p.payment_type)         AS payment_type,
        MAX(p.payment_installments) AS installments
    FROM payments p
    JOIN v_valid_orders o USING (order_id)
    GROUP BY p.order_id
)
SELECT
    payment_type,
    COUNT(*)                                    AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
    ROUND(AVG(paid_value), 2)                   AS avg_paid,
    ROUND(AVG(installments), 2)                 AS avg_installments,
    ROUND(100.0 * SUM(CASE WHEN installments > 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS installment_share_pct
FROM per_order
GROUP BY payment_type
ORDER BY orders DESC;

-- @query: order_value_buckets
WITH per_order AS (
    SELECT o.order_id, SUM(i.price) AS order_value
    FROM v_valid_orders o
    JOIN order_items i USING (order_id)
    GROUP BY o.order_id
)
SELECT
    CASE
        WHEN order_value < 50   THEN '1. < R$50'
        WHEN order_value < 100  THEN '2. R$50-100'
        WHEN order_value < 200  THEN '3. R$100-200'
        WHEN order_value < 500  THEN '4. R$200-500'
        WHEN order_value < 1000 THEN '5. R$500-1k'
        ELSE '6. >= R$1k'
    END AS bucket,
    COUNT(*)                                        AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
    ROUND(SUM(order_value), 2)                      AS gmv,
    ROUND(100.0 * SUM(order_value) / SUM(SUM(order_value)) OVER (), 2) AS gmv_share_pct,
    ROUND(AVG(order_value), 2)                      AS avg_order_value
FROM per_order
GROUP BY bucket
ORDER BY bucket;
