-- Schema for the analysis database (DuckDB, embedded - no server needed).
--
-- Built by scripts/02_build_duckdb.py, which replaces the __RAW__ placeholder
-- with the absolute path to data/raw. Re-running this file rebuilds every table
-- and view from the CSVs, so the database is always reproducible.
--
-- Note on types: the CSVs store missing timestamps as empty strings, so every
-- cast uses TRY_CAST. A plain CAST would abort on the first empty value.

CREATE OR REPLACE TABLE orders AS
SELECT
    order_id,
    customer_id,
    order_status                                   AS status,
    TRY_CAST(order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
    TRY_CAST(order_approved_at AS TIMESTAMP)        AS approved_ts,
    TRY_CAST(order_delivered_carrier_date AS TIMESTAMP)  AS carrier_ts,
    TRY_CAST(order_delivered_customer_date AS TIMESTAMP) AS delivered_ts,
    TRY_CAST(order_estimated_delivery_date AS TIMESTAMP) AS estimated_ts
FROM read_csv('__RAW__/olist_orders_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE order_items AS
SELECT
    order_id,
    CAST(order_item_id AS INTEGER)      AS order_item_id,
    product_id,
    seller_id,
    TRY_CAST(shipping_limit_date AS TIMESTAMP) AS shipping_limit_date,
    CAST(price AS DOUBLE)               AS price,
    CAST(freight_value AS DOUBLE)       AS freight_value
FROM read_csv('__RAW__/olist_order_items_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE customers AS
SELECT customer_id, customer_unique_id, customer_zip_code_prefix, customer_city, customer_state
FROM read_csv('__RAW__/olist_customers_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE payments AS
SELECT
    order_id,
    CAST(payment_sequential AS INTEGER) AS payment_sequential,
    payment_type,
    CAST(payment_installments AS INTEGER) AS payment_installments,
    CAST(payment_value AS DOUBLE) AS payment_value
FROM read_csv('__RAW__/olist_order_payments_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE reviews AS
SELECT
    review_id,
    order_id,
    CAST(review_score AS INTEGER) AS review_score,
    TRY_CAST(review_comment_title AS VARCHAR) AS review_comment_title,
    TRY_CAST(review_comment_message AS VARCHAR) AS review_comment_message,
    TRY_CAST(review_creation_date AS TIMESTAMP) AS review_creation_date,
    TRY_CAST(review_answer_timestamp AS TIMESTAMP) AS review_answer_timestamp
FROM read_csv('__RAW__/olist_order_reviews_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE products AS
SELECT
    product_id,
    product_category_name,
    CAST(product_name_lenght AS INTEGER) AS name_length,
    CAST(product_description_lenght AS INTEGER) AS description_length,
    CAST(product_photos_qty AS INTEGER) AS photos_qty,
    CAST(product_weight_g AS DOUBLE) AS weight_g
FROM read_csv('__RAW__/olist_products_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE sellers AS
SELECT seller_id, seller_zip_code_prefix, seller_city, seller_state
FROM read_csv('__RAW__/olist_sellers_dataset.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE categories AS
SELECT product_category_name, product_category_name_english
FROM read_csv('__RAW__/product_category_name_translation.csv', header = true, all_varchar = true);

-- Geolocation is one-to-many on zip prefix (52.6 rows per prefix on average,
-- up to 1,146). Collapse to one coordinate per prefix before any join, or the
-- customer table multiplies and state-level GMV doubles.
CREATE OR REPLACE TABLE geo_zip AS
SELECT
    geolocation_zip_code_prefix                AS zip_code_prefix,
    median(CAST(geolocation_lat AS DOUBLE))    AS lat,
    median(CAST(geolocation_lng AS DOUBLE))    AS lng
FROM read_csv('__RAW__/olist_geolocation_dataset.csv', header = true, all_varchar = true)
GROUP BY geolocation_zip_code_prefix;

-- ---------------------------------------------------------------------------
-- Derived views: the analysis window and the "valid order" definition live here
-- so that every query inherits the same rules.
-- ---------------------------------------------------------------------------

CREATE OR REPLACE VIEW v_orders AS
SELECT
    *,
    (status NOT IN ('canceled', 'unavailable')) AS is_valid,
    strftime(purchase_ts, '%Y-%m')              AS month,
    (delivered_ts IS NOT NULL)                  AS is_delivered,
    date_diff('second', purchase_ts, delivered_ts) / 86400.0 AS delivery_days,
    (delivered_ts IS NOT NULL AND delivered_ts > estimated_ts) AS late
FROM orders;

CREATE OR REPLACE VIEW v_window_orders AS
SELECT *
FROM v_orders
WHERE purchase_ts >= TIMESTAMP '2017-01-01'
  AND purchase_ts <  TIMESTAMP '2018-09-01';

CREATE OR REPLACE VIEW v_valid_orders AS
SELECT *
FROM v_window_orders
WHERE is_valid;
