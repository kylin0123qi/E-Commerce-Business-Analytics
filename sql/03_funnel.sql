-- Fulfilment funnel.
-- Run: .venv/Scripts/python.exe scripts/03_run_sql.py sql/03_funnel.sql
--
-- What this is NOT: a browsing-to-purchase conversion funnel. Olist ships no
-- page view, cart or session data, so the earliest observable event is an order.
-- The funnel below therefore starts at "order placed" and tracks what happens
-- afterwards: payment approval -> carrier handover -> delivery to customer.
--
-- Population: v_valid_orders (window 2017-01..2018-08, canceled/unavailable
-- excluded). Orders that never got delivered stay in the denominator, which is
-- the point of a funnel - otherwise the drop-off disappears.

-- @query: funnel_stages
WITH base AS (
    SELECT * FROM v_valid_orders
),
stages AS (
    SELECT 1 AS ord, 'placed'    AS stage, COUNT(*) AS n,
           NULL::DOUBLE AS med FROM base
    UNION ALL
    SELECT 2, 'paid', COUNT(*),
           median(date_diff('second', purchase_ts, approved_ts) / 86400.0)
    FROM base WHERE approved_ts IS NOT NULL
    UNION ALL
    SELECT 3, 'shipped', COUNT(*),
           median(date_diff('second', purchase_ts, carrier_ts) / 86400.0)
    FROM base WHERE carrier_ts IS NOT NULL
    UNION ALL
    SELECT 4, 'delivered', COUNT(*),
           median(date_diff('second', purchase_ts, delivered_ts) / 86400.0)
    FROM base WHERE delivered_ts IS NOT NULL
)
SELECT
    stage,
    n                                                   AS orders,
    ROUND(100.0 * n / (SELECT COUNT(*) FROM base), 3)   AS pct_of_placed,
    n - LAG(n) OVER (ORDER BY ord)                      AS drop_from_prev,
    ROUND(med, 2)                                       AS median_days_since_purchase
FROM stages
ORDER BY ord;

-- @query: stage_durations
WITH legs AS (
    SELECT 'placed_to_paid' AS leg, date_diff('second', purchase_ts, approved_ts) / 86400.0 AS days FROM v_valid_orders
    UNION ALL
    SELECT 'paid_to_shipped', date_diff('second', approved_ts, carrier_ts) / 86400.0 FROM v_valid_orders
    UNION ALL
    SELECT 'shipped_to_delivered', date_diff('second', carrier_ts, delivered_ts) / 86400.0 FROM v_valid_orders
    UNION ALL
    SELECT 'placed_to_delivered', date_diff('second', purchase_ts, delivered_ts) / 86400.0 FROM v_valid_orders
)
SELECT
    leg,
    COUNT(days)                         AS n,
    ROUND(median(days), 2)              AS median_days,
    ROUND(quantile_cont(days, 0.9), 2)  AS p90_days,
    ROUND(MAX(days), 2)                 AS max_days
FROM legs
GROUP BY leg
ORDER BY CASE leg
    WHEN 'placed_to_paid' THEN 1 WHEN 'paid_to_shipped' THEN 2
    WHEN 'shipped_to_delivered' THEN 3 ELSE 4 END;

-- @query: monthly_completion
SELECT
    o.month,
    COUNT(*)                                        AS placed,
    COUNT(o.approved_ts)                            AS paid,
    COUNT(o.carrier_ts)                             AS shipped,
    COUNT(o.delivered_ts)                           AS delivered,
    ROUND(100.0 * COUNT(o.delivered_ts) / COUNT(*), 3) AS delivered_pct,
    ROUND(median(o.delivery_days), 2)               AS median_delivery_days,
    SUM(CASE WHEN o.late THEN 1 ELSE 0 END)         AS late_orders,
    ROUND(100.0 * SUM(CASE WHEN o.late THEN 1 ELSE 0 END) / NULLIF(COUNT(o.delivered_ts), 0), 3) AS late_pct_of_delivered
FROM v_valid_orders o
GROUP BY o.month
ORDER BY o.month;
