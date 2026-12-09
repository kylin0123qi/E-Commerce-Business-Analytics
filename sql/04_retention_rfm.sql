-- Retention, RFM base and delivery-experience queries (batch 3).
--
-- Run: .venv/Scripts/python.exe scripts/03_run_sql.py sql/04_retention_rfm.sql
--
-- Customer identity: every query below groups by customer_unique_id. Olist's
-- customer_id is order-scoped (99,441 ids for 96,096 people), so grouping by it
-- would report a repeat rate near zero by construction. See data/README.md 4.1.

-- @query: repeat_rate
-- LEFT JOIN on order_items on purpose: a handful of valid orders carry no line
-- item (they were billed but never fulfilled), and those customers still bought
-- something. An inner join would silently drop 4 buyers and make the repeat rate
-- depend on whether an order happened to have items.
WITH per_customer AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS orders,
        COALESCE(SUM(i.price), 0)  AS gmv
    FROM v_valid_orders o
    JOIN customers c USING (customer_id)
    LEFT JOIN order_items i USING (order_id)
    GROUP BY 1
)
SELECT
    COUNT(*)                                                        AS buyers,
    SUM(CASE WHEN orders >= 2 THEN 1 ELSE 0 END)                    AS repeat_buyers,
    ROUND(100.0 * SUM(CASE WHEN orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 3) AS repeat_rate_pct,
    SUM(CASE WHEN orders >= 3 THEN 1 ELSE 0 END)                    AS buyers_3plus,
    ROUND(100.0 * SUM(CASE WHEN orders >= 3 THEN 1 ELSE 0 END) / COUNT(*), 3) AS rate_3plus_pct,
    ROUND(SUM(CASE WHEN orders >= 2 THEN gmv ELSE 0 END), 2)        AS repeat_gmv,
    ROUND(100.0 * SUM(CASE WHEN orders >= 2 THEN gmv ELSE 0 END) / SUM(gmv), 2) AS repeat_gmv_share_pct
FROM per_customer;

-- @query: cohort_retention
WITH first_purchase AS (
    SELECT
        c.customer_unique_id,
        MIN(o.purchase_ts) AS first_ts
    FROM v_valid_orders o
    JOIN customers c USING (customer_id)
    GROUP BY 1
),
activity AS (
    SELECT
        c.customer_unique_id,
        strftime(f.first_ts, '%Y-%m') AS cohort,
        date_diff(
            'month',
            date_trunc('month', f.first_ts),
            date_trunc('month', o.purchase_ts)
        ) AS month_index
    FROM v_valid_orders o
    JOIN customers c USING (customer_id)
    JOIN first_purchase f USING (customer_unique_id)
)
SELECT
    cohort,
    month_index,
    COUNT(DISTINCT customer_unique_id) AS customers
FROM activity
GROUP BY 1, 2
ORDER BY 1, 2;

-- @query: repurchase_interval
-- Days between consecutive orders of the same real customer, plus how long the
-- observation window is, so the reader can tell censoring from real behaviour.
WITH sequenced AS (
    SELECT
        c.customer_unique_id,
        o.purchase_ts,
        LAG(o.purchase_ts) OVER (PARTITION BY c.customer_unique_id ORDER BY o.purchase_ts) AS prev_ts
    FROM v_valid_orders o
    JOIN customers c USING (customer_id)
),
gaps AS (
    SELECT date_diff('day', prev_ts, purchase_ts) AS gap_days
    FROM sequenced
    WHERE prev_ts IS NOT NULL
)
SELECT
    COUNT(*)                        AS repeat_purchases,
    ROUND(median(gap_days), 1)      AS median_gap_days,
    ROUND(quantile_cont(gap_days, 0.25), 1) AS p25_gap_days,
    ROUND(quantile_cont(gap_days, 0.75), 1) AS p75_gap_days,
    ROUND(100.0 * SUM(CASE WHEN gap_days <= 30 THEN 1 ELSE 0 END) / COUNT(*), 1) AS within_30d_pct,
    ROUND(100.0 * SUM(CASE WHEN gap_days <= 90 THEN 1 ELSE 0 END) / COUNT(*), 1) AS within_90d_pct
FROM gaps;

-- @query: rfm_base
-- Recency is measured against the last day of the analysis window, not against
-- "today": using today's date would make every customer look abandoned.
WITH per_customer AS (
    SELECT
        c.customer_unique_id,
        date_diff('day', CAST(MAX(o.purchase_ts) AS DATE), DATE '2018-08-31') AS recency_days,
        COUNT(DISTINCT o.order_id) AS frequency,
        COALESCE(SUM(i.price), 0)  AS monetary
    FROM v_valid_orders o
    JOIN customers c USING (customer_id)
    LEFT JOIN order_items i USING (order_id)
    GROUP BY 1
)
SELECT
    COUNT(*)                            AS customers,
    ROUND(AVG(recency_days), 2)         AS avg_recency_days,
    ROUND(median(recency_days), 2)      AS med_recency_days,
    ROUND(AVG(frequency), 4)            AS avg_frequency,
    ROUND(median(frequency), 2)         AS med_frequency,
    ROUND(AVG(monetary), 2)             AS avg_monetary,
    ROUND(median(monetary), 2)          AS med_monetary,
    ROUND(SUM(monetary), 2)             AS total_gmv
FROM per_customer;

-- @query: late_by_state
SELECT
    c.customer_state,
    COUNT(*)                            AS delivered_orders,
    SUM(CASE WHEN o.late THEN 1 ELSE 0 END) AS late_orders,
    ROUND(100.0 * SUM(CASE WHEN o.late THEN 1 ELSE 0 END) / COUNT(*), 2) AS late_pct,
    ROUND(median(o.delivery_days), 2)   AS median_delivery_days
FROM v_valid_orders o
JOIN customers c USING (customer_id)
WHERE o.delivered_ts IS NOT NULL
GROUP BY 1
ORDER BY delivered_orders DESC;

-- @query: review_vs_delivery
-- Reviews are one-to-many (a few orders carry 2-3 review rows), so they are
-- averaged to order grain before use; otherwise orders with several reviews
-- would be weighted more heavily.
WITH review_order AS (
    SELECT order_id, AVG(review_score) AS score
    FROM reviews
    GROUP BY 1
)
SELECT
    CASE WHEN o.late THEN 'late' ELSE 'on_time' END AS delivery_group,
    COUNT(*)                                        AS orders,
    ROUND(AVG(r.score), 3)                          AS avg_review_score,
    ROUND(100.0 * SUM(CASE WHEN r.score <= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS bad_review_pct,
    ROUND(100.0 * SUM(CASE WHEN r.score = 5 THEN 1 ELSE 0 END) / COUNT(*), 2)  AS five_star_pct
FROM v_valid_orders o
JOIN review_order r USING (order_id)
WHERE o.delivered_ts IS NOT NULL
GROUP BY 1;
