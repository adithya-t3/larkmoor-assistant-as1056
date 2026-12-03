-- Aggregated gold tables for the dashboard and for questions about promotions
-- and distributors. All built from gold_sales so the calendar rule is applied once.

CREATE OR REFRESH MATERIALIZED VIEW gold_revenue_quarterly (
  fiscal_year            COMMENT 'Financial year (= calendar year).',
  fiscal_quarter         COMMENT 'Quarter 1-4.',
  quarter_label          COMMENT 'Readable quarter label, e.g. "Q2 FY2026".',
  region                 COMMENT 'North, South or West.',
  category               COMMENT 'Snacks, Beverages, Breakfast, or Sauces & Spreads.',
  channel                COMMENT 'Store channel.',
  units                  COMMENT 'Units sold.',
  gross_revenue_usd      COMMENT 'Gross revenue in USD.',
  discount_usd           COMMENT 'Promotional discount in USD.',
  net_revenue_usd        COMMENT 'Net revenue in USD.',
  promo_net_revenue_usd  COMMENT 'Net revenue from rows where a promotion applied.'
)
COMMENT 'Net revenue, gross revenue, discount and units by financial quarter, region, category and channel. Feeds the dashboard.'
AS SELECT
  fiscal_year, fiscal_quarter, quarter_label, region, category, channel,
  SUM(units)                                              AS units,
  SUM(gross_revenue_usd)                                  AS gross_revenue_usd,
  SUM(discount_usd)                                       AS discount_usd,
  SUM(net_revenue_usd)                                    AS net_revenue_usd,
  SUM(CASE WHEN on_promotion THEN net_revenue_usd ELSE 0 END) AS promo_net_revenue_usd
FROM gold_sales
GROUP BY fiscal_year, fiscal_quarter, quarter_label, region, category, channel;

CREATE OR REFRESH MATERIALIZED VIEW gold_promotions (
  promo_id                     COMMENT 'Promotion ID, e.g. PR-2026-014.',
  sku                          COMMENT 'Promoted product SKU.',
  product_name                 COMMENT 'Promoted product name.',
  category                     COMMENT 'Category of the promoted product.',
  list_price_usd               COMMENT 'List price of the promoted product in USD.',
  region                       COMMENT 'Region the promotion ran in.',
  start_date                   COMMENT 'First day of the promotion.',
  end_date                     COMMENT 'Last day of the promotion.',
  start_fiscal_year            COMMENT 'Financial year of start_date. Use for "promotions that started in FY...".',
  start_fiscal_quarter         COMMENT 'Quarter of start_date. Use for "promotions that started in Q...".',
  start_quarter_label          COMMENT 'Readable label of the start quarter, e.g. "Q2 FY2026".',
  duration_days                COMMENT 'Length of the promotion in days, counting both start and end dates.',
  discount_pct                 COMMENT 'Promotional discount in percent.',
  mechanic                     COMMENT 'Promotion mechanic: Temporary price reduction, Multi-buy, or Feature and display.',
  previous_promo_id            COMMENT 'Previous promotion on the same product in the same region, if any.',
  days_since_previous_promo    COMMENT 'Days between the previous promotion''s end date and this promotion''s start date, for the same product and region.',
  promos_same_product_region_in_year COMMENT 'Number of promotions on the same product and region that started in the same financial year.',
  weeks_with_sales             COMMENT 'Number of distinct weeks with sales recorded against this promotion.',
  stores_with_sales            COMMENT 'Number of distinct stores with sales recorded against this promotion.',
  units                        COMMENT 'Units sold under this promotion.',
  gross_revenue_usd            COMMENT 'Gross revenue under this promotion, USD.',
  discount_usd                 COMMENT 'Discount given under this promotion, USD.',
  net_revenue_usd              COMMENT 'Net revenue under this promotion, USD.'
)
COMMENT 'One row per promotion with its product, region, dates, duration, discount, mechanic, spacing from the previous promotion and actual sales. Use with the trade promotion policy to check compliance.'
AS
WITH promo_sales AS (
  SELECT promo_id,
         COUNT(DISTINCT week_start) AS weeks_with_sales,
         COUNT(DISTINCT store_id)   AS stores_with_sales,
         SUM(units)                 AS units,
         SUM(gross_revenue_usd)     AS gross_revenue_usd,
         SUM(discount_usd)          AS discount_usd,
         SUM(net_revenue_usd)       AS net_revenue_usd
  FROM gold_sales
  WHERE promo_id IS NOT NULL
  GROUP BY promo_id
),
ordered AS (
  SELECT pr.*,
         LAG(pr.promo_id) OVER (PARTITION BY pr.sku, pr.region ORDER BY pr.start_date) AS previous_promo_id,
         LAG(pr.end_date) OVER (PARTITION BY pr.sku, pr.region ORDER BY pr.start_date) AS previous_end_date,
         COUNT(*) OVER (PARTITION BY pr.sku, pr.region, year(pr.start_date))           AS promos_same_product_region_in_year
  FROM promotions pr
)
SELECT
  o.promo_id,
  o.sku,
  p.product_name,
  p.category,
  p.list_price_usd,
  o.region,
  o.start_date,
  o.end_date,
  year(o.start_date)                                              AS start_fiscal_year,
  quarter(o.start_date)                                           AS start_fiscal_quarter,
  concat('Q', quarter(o.start_date), ' FY', year(o.start_date))   AS start_quarter_label,
  datediff(o.end_date, o.start_date) + 1                          AS duration_days,
  o.discount_pct,
  o.mechanic,
  o.previous_promo_id,
  datediff(o.start_date, o.previous_end_date)                     AS days_since_previous_promo,
  o.promos_same_product_region_in_year,
  ps.weeks_with_sales,
  ps.stores_with_sales,
  ps.units,
  ps.gross_revenue_usd,
  ps.discount_usd,
  ps.net_revenue_usd
FROM ordered o
JOIN products p ON o.sku = p.sku
LEFT JOIN promo_sales ps ON o.promo_id = ps.promo_id;

CREATE OR REFRESH MATERIALIZED VIEW gold_distributor_quarterly (
  distributor_id      COMMENT 'Distributor ID, e.g. D01.',
  distributor_name    COMMENT 'Distributor name, e.g. Northline Distribution.',
  fiscal_year         COMMENT 'Financial year (= calendar year).',
  fiscal_quarter      COMMENT 'Quarter 1-4.',
  quarter_label       COMMENT 'Readable quarter label, e.g. "Q2 FY2026".',
  stores              COMMENT 'Number of stores supplied by the distributor that had sales in the quarter.',
  units               COMMENT 'Units sold through the distributor''s stores.',
  gross_revenue_usd   COMMENT 'Gross revenue through the distributor''s stores, USD.',
  discount_usd        COMMENT 'Promotional discount through the distributor''s stores, USD.',
  net_revenue_usd     COMMENT 'Net revenue through the distributor''s stores, USD.'
)
COMMENT 'Sales through each distributor''s stores by financial quarter. Use with the distribution agreement to work out volume rebates.'
AS SELECT
  distributor_id, distributor_name, fiscal_year, fiscal_quarter, quarter_label,
  COUNT(DISTINCT store_id)   AS stores,
  SUM(units)                 AS units,
  SUM(gross_revenue_usd)     AS gross_revenue_usd,
  SUM(discount_usd)          AS discount_usd,
  SUM(net_revenue_usd)       AS net_revenue_usd
FROM gold_sales
GROUP BY distributor_id, distributor_name, fiscal_year, fiscal_quarter, quarter_label;
