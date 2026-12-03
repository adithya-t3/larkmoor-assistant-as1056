-- Reference tables: policy rules and product facts taken from the company documents (ADR 0001).
-- Source CSVs are in src/pipeline/reference/ in this repo, deployed with the bundle's files.
-- Claude extracted each row once and a person checked it against the cited page.
-- Every row carries source_document and source_page so answers can cite the page.
-- ${reference_path} comes from the pipeline configuration.

CREATE OR REFRESH MATERIALIZED VIEW ref_promotion_limits (
  CONSTRAINT category_present EXPECT (category IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Trade promotion policy limits per product category: maximum discount (percent of list price) and maximum duration (28 days = 4 weeks). From document 02 Trade promotion policy, page 2.'
AS SELECT category, max_discount_pct, max_duration_days, source_document, source_page
FROM read_files('${reference_path}/ref_promotion_limits.csv', format => 'csv', header => true,
  schema => 'category STRING, max_discount_pct INT, max_duration_days INT, source_document STRING, source_page INT');

CREATE OR REFRESH MATERIALIZED VIEW ref_price_ceilings (
  CONSTRAINT category_present EXPECT (category IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'List price ceiling per pack for each product category. A product may be above its ceiling only with written approval from the Chief Commercial Officer. From document 03 Pricing and price ladder guidelines, page 1.'
AS SELECT category, list_price_ceiling_usd, source_document, source_page
FROM read_files('${reference_path}/ref_price_ceilings.csv', format => 'csv', header => true,
  schema => 'category STRING, list_price_ceiling_usd DECIMAL(10,2), source_document STRING, source_page INT');

CREATE OR REFRESH MATERIALIZED VIEW ref_price_endings
COMMENT 'Allowed endings for list prices (.29, .49, .79, .99). From document 03 Pricing and price ladder guidelines, page 1.'
AS SELECT price_ending, source_document, source_page
FROM read_files('${reference_path}/ref_price_endings.csv', format => 'csv', header => true,
  schema => 'price_ending STRING, source_document STRING, source_page INT');

CREATE OR REFRESH MATERIALIZED VIEW ref_rebate_tiers (
  CONSTRAINT distributor_present EXPECT (distributor_id IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Quarterly volume rebate tiers in distribution agreements. Only Northline Distribution (D01) has an agreement in the documents. A tier covers volumes from min_volume_usd (inclusive) up to max_volume_usd (exclusive, NULL for the top tier). From document 04 Distribution agreement: Northline Distribution, page 2.'
AS SELECT distributor_id, tier, min_volume_usd, max_volume_usd, rebate_rate_pct, source_document, source_page
FROM read_files('${reference_path}/ref_rebate_tiers.csv', format => 'csv', header => true,
  schema => 'distributor_id STRING, tier INT, min_volume_usd DECIMAL(14,2), max_volume_usd DECIMAL(14,2), rebate_rate_pct DECIMAL(4,1), source_document STRING, source_page INT');

CREATE OR REFRESH MATERIALIZED VIEW ref_product_specs (
  CONSTRAINT sku_present EXPECT (sku IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT shelf_life_present EXPECT (shelf_life_days IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Product specifications: shelf life (days from manufacture), allergens (semicolon-separated, "None" if none), storage and units per case. From document 07 Product specification catalog, September 2026 edition.'
AS SELECT sku, shelf_life_days, allergens, storage, units_per_case, source_document, source_page
FROM read_files('${reference_path}/ref_product_specs.csv', format => 'csv', header => true,
  schema => 'sku STRING, shelf_life_days INT, allergens STRING, storage STRING, units_per_case INT, source_document STRING, source_page INT');
