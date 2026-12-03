-- gold_sales: the main fact table for Genie and the dashboard.
-- One row per store, product and week, with product, store, distributor and
-- promotion attributes joined on, plus calendar columns.
-- Calendar rule: a week belongs to the month, quarter and financial year of its
-- week_start (Monday). The financial year is the calendar year.

CREATE OR REFRESH MATERIALIZED VIEW gold_sales (
  week_start          COMMENT 'Monday that starts the sales week. The week counts in the month, quarter and year of this date.',
  fiscal_year         COMMENT 'Financial year of week_start. The financial year is the calendar year, e.g. 2026 = FY2026.',
  fiscal_quarter      COMMENT 'Quarter (1-4) of week_start within the financial year. Q3 = July to September.',
  quarter_label       COMMENT 'Readable quarter label, e.g. "Q2 FY2026".',
  month_start         COMMENT 'First day of the month of week_start. Use for monthly questions such as "in August 2026".',
  store_id            COMMENT 'Store identifier, e.g. ST-001.',
  store_name          COMMENT 'Store name.',
  retailer            COMMENT 'Retailer that runs the store; "Larkmoor Online" for Larkmoor''s own online stores.',
  region              COMMENT 'Sales region of the store: North, South or West.',
  city                COMMENT 'City of the store.',
  channel             COMMENT 'Sales channel of the store: Retail (57 partner stores) or E-commerce (3 Larkmoor Online stores, one per region).',
  format              COMMENT 'Store format: Supermarket, Convenience, Hypermarket or Online.',
  distributor_id      COMMENT 'Distributor that supplies the store, e.g. D01.',
  distributor_name    COMMENT 'Distributor name, e.g. Northline Distribution.',
  sku                 COMMENT 'Product SKU, e.g. LM-SN-01.',
  product_name        COMMENT 'Product name without pack size, e.g. Kettlebright Sea Salt Kettle Chips.',
  brand               COMMENT 'Product brand.',
  category            COMMENT 'Product category: Snacks, Beverages, Breakfast, or Sauces & Spreads.',
  pack_size           COMMENT 'Pack size, e.g. 150 g.',
  list_price_usd      COMMENT 'Product list price in USD.',
  units               COMMENT 'Units sold in the week.',
  gross_revenue_usd   COMMENT 'Gross revenue in USD before promotional discount.',
  discount_usd        COMMENT 'Promotional discount in USD.',
  net_revenue_usd     COMMENT 'Net revenue in USD = gross revenue minus promotional discount. "Revenue" means net revenue unless stated otherwise.',
  promo_id            COMMENT 'Promotion ID when a promotion applied to this row, otherwise NULL.',
  on_promotion        COMMENT 'True when a promotion applied to this row.',
  promo_mechanic      COMMENT 'Mechanic of the applied promotion, e.g. Multi-buy.',
  promo_discount_pct  COMMENT 'Discount percentage of the applied promotion.'
)
COMMENT 'Weekly Larkmoor sales by store and product, enriched with product, store, distributor, promotion and financial calendar attributes. Main table for revenue and units questions.'
AS SELECT
  s.week_start,
  year(s.week_start)                                              AS fiscal_year,
  quarter(s.week_start)                                           AS fiscal_quarter,
  concat('Q', quarter(s.week_start), ' FY', year(s.week_start))   AS quarter_label,
  CAST(date_trunc('MONTH', s.week_start) AS DATE)                 AS month_start,
  s.store_id,
  st.store_name,
  st.retailer,
  st.region,
  st.city,
  st.channel,
  st.format,
  st.distributor_id,
  d.distributor_name,
  s.sku,
  p.product_name,
  p.brand,
  p.category,
  p.pack_size,
  p.list_price_usd,
  s.units,
  s.gross_revenue_usd,
  s.discount_usd,
  s.net_revenue_usd,
  s.promo_id,
  s.promo_id IS NOT NULL                                          AS on_promotion,
  pr.mechanic                                                     AS promo_mechanic,
  pr.discount_pct                                                 AS promo_discount_pct
FROM sales s
JOIN stores st        ON s.store_id = st.store_id
JOIN products p       ON s.sku = p.sku
LEFT JOIN distributors d ON st.distributor_id = d.distributor_id
LEFT JOIN promotions pr  ON s.promo_id = pr.promo_id;
