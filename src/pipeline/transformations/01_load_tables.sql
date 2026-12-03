-- Load the five Larkmoor CSVs from the data volume, as-is. Nothing here writes to it.
-- The tables are clean (see the problem statement), so no cleaning is done:
-- each load only applies explicit column types.
-- The key-column expectations fail the update if a column comes back NULL, which is
-- what happens when a column name here doesn't match the CSV header.
-- ${source_path} comes from the pipeline configuration (resources/larkmoor_pipeline.pipeline.yml).

CREATE OR REFRESH MATERIALIZED VIEW products (
  CONSTRAINT sku_present EXPECT (sku IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT product_name_present EXPECT (product_name IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT category_present EXPECT (category IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT list_price_usd_present EXPECT (list_price_usd IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'The 40 Larkmoor products: SKU, name, brand, category, pack size, list price (USD) and launch date. Loaded as-is from products.csv.'
AS SELECT sku, product_name, brand, category, pack_size, list_price_usd, launch_date
FROM read_files(
  '${source_path}/products.csv',
  format => 'csv', header => true,
  schema => 'sku STRING, product_name STRING, brand STRING, category STRING, pack_size STRING, list_price_usd DECIMAL(10,2), launch_date DATE'
);

CREATE OR REFRESH MATERIALIZED VIEW stores (
  CONSTRAINT store_id_present EXPECT (store_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT region_present EXPECT (region IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT channel_present EXPECT (channel IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'The 60 stores: 57 partner stores and 3 Larkmoor Online stores, with retailer, region, city, channel, format, distributor and opening date. Loaded as-is from stores.csv.'
AS SELECT store_id, store_name, retailer, region, city, channel, format, distributor_id, opened_date
FROM read_files(
  '${source_path}/stores.csv',
  format => 'csv', header => true,
  schema => 'store_id STRING, store_name STRING, retailer STRING, region STRING, city STRING, channel STRING, format STRING, distributor_id STRING, opened_date DATE'
);

CREATE OR REFRESH MATERIALIZED VIEW distributors (
  CONSTRAINT distributor_id_present EXPECT (distributor_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT distributor_name_present EXPECT (distributor_name IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT region_present EXPECT (region IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'The 6 distributors with their region. Loaded as-is from distributors.csv.'
AS SELECT distributor_id, distributor_name, region
FROM read_files(
  '${source_path}/distributors.csv',
  format => 'csv', header => true,
  schema => 'distributor_id STRING, distributor_name STRING, region STRING'
);

CREATE OR REFRESH MATERIALIZED VIEW promotions (
  CONSTRAINT promo_id_present EXPECT (promo_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT sku_present EXPECT (sku IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT region_present EXPECT (region IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT start_date_present EXPECT (start_date IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT end_date_present EXPECT (end_date IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT discount_pct_present EXPECT (discount_pct IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'The 134 promotions: one product in one region between a start and end date, with a percentage discount and a mechanic. Loaded as-is from promotions.csv.'
AS SELECT promo_id, sku, region, start_date, end_date, discount_pct, mechanic
FROM read_files(
  '${source_path}/promotions.csv',
  format => 'csv', header => true,
  schema => 'promo_id STRING, sku STRING, region STRING, start_date DATE, end_date DATE, discount_pct INT, mechanic STRING'
);

CREATE OR REFRESH MATERIALIZED VIEW sales (
  CONSTRAINT week_start_present EXPECT (week_start IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT store_id_present EXPECT (store_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT sku_present EXPECT (sku IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT units_present EXPECT (units IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT net_revenue_usd_present EXPECT (net_revenue_usd IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Weekly sales: one row per store, product and week (weeks start on Monday). Loaded as-is from sales.csv.'
AS SELECT week_start, store_id, sku, units, gross_revenue_usd, discount_usd, net_revenue_usd, promo_id
FROM read_files(
  '${source_path}/sales.csv',
  format => 'csv', header => true,
  schema => 'week_start DATE, store_id STRING, sku STRING, units INT, gross_revenue_usd DECIMAL(12,2), discount_usd DECIMAL(12,2), net_revenue_usd DECIMAL(12,2), promo_id STRING'
);
