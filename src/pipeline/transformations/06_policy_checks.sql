-- Policy checks: the document rules (reference tables) applied to the sales data, so Genie
-- selects ready answers and doesn't reason them out (ADR 0001). Every row cites its source page.

CREATE OR REFRESH MATERIALIZED VIEW gold_promotion_compliance (
  promo_id              COMMENT 'Promotion ID, e.g. PR-2026-022.',
  sku                   COMMENT 'Promoted product SKU.',
  product_name          COMMENT 'Promoted product name.',
  category              COMMENT 'Category of the promoted product.',
  region                COMMENT 'Region the promotion ran in.',
  start_date            COMMENT 'First day of the promotion.',
  end_date              COMMENT 'Last day of the promotion.',
  start_fiscal_year     COMMENT 'Financial year of start_date. A breach is reported in the quarter the promotion starts.',
  start_fiscal_quarter  COMMENT 'Quarter of start_date.',
  start_quarter_label   COMMENT 'Readable start quarter, e.g. "Q2 FY2026". Use for "promotions that started in Q2 FY2026".',
  discount_pct          COMMENT 'Promotional discount in percent of list price.',
  duration_days         COMMENT 'Length of the promotion in days, both ends included.',
  mechanic              COMMENT 'Promotion mechanic.',
  rule                  COMMENT 'Policy rule checked: Maximum discount, Maximum duration, One promotion at a time, or Request at least 6 weeks ahead.',
  policy_section        COMMENT 'Section of the trade promotion policy that states the rule, e.g. 3.1.',
  result                COMMENT 'Breach, Pass, or Cannot check (the data has no way to check the rule).',
  detail                COMMENT 'Plain-English explanation, e.g. "Discount 25% is above the Beverages maximum of 20%".',
  source_document       COMMENT 'Document that states the rule.',
  source_page           COMMENT 'Page of source_document that states the rule.'
)
COMMENT 'One row per promotion and trade promotion policy rule, with the result (Breach, Pass, or Cannot check) and the page that states the rule. "Which promotions broke the policy" = rows with result = Breach. The 6-week request rule cannot be checked because the data has no request dates.'
AS
WITH overlaps AS (
  SELECT a.promo_id, concat_ws(', ', collect_list(b.promo_id)) AS overlapping_promo_ids
  FROM promotions a
  JOIN promotions b
    ON a.sku = b.sku AND a.region = b.region AND a.promo_id <> b.promo_id
   AND a.start_date <= b.end_date AND b.start_date <= a.end_date
  GROUP BY a.promo_id
),
base AS (
  SELECT g.*, l.max_discount_pct, l.max_duration_days, l.source_document, l.source_page, o.overlapping_promo_ids
  FROM gold_promotions g
  JOIN ref_promotion_limits l ON g.category = l.category
  LEFT JOIN overlaps o ON g.promo_id = o.promo_id
),
checks AS (
  SELECT *, 'Maximum discount' AS rule, '3.1' AS policy_section,
         CASE WHEN discount_pct > max_discount_pct THEN 'Breach' ELSE 'Pass' END AS result,
         concat('Discount ', discount_pct, '% against the ', category, ' maximum of ', max_discount_pct, '%') AS detail
  FROM base
  UNION ALL
  SELECT *, 'Maximum duration', '3.2',
         CASE WHEN duration_days > max_duration_days THEN 'Breach' ELSE 'Pass' END,
         concat('Ran ', duration_days, ' days against the maximum of ', max_duration_days, ' days (4 weeks)')
  FROM base
  UNION ALL
  SELECT *, 'One promotion at a time', '3.3',
         CASE WHEN overlapping_promo_ids IS NOT NULL THEN 'Breach' ELSE 'Pass' END,
         coalesce(concat('Overlaps ', overlapping_promo_ids, ' on the same product in the same region'),
                  'No other promotion on the same product in the same region at the same time')
  FROM base
  UNION ALL
  SELECT *, 'Request at least 6 weeks ahead', '3.4', 'Cannot check',
         'The sales data has no request or approval dates, so this rule cannot be checked'
  FROM base
)
SELECT promo_id, sku, product_name, category, region, start_date, end_date,
       start_fiscal_year, start_fiscal_quarter, start_quarter_label,
       discount_pct, duration_days, mechanic,
       rule, policy_section, result, detail, source_document, source_page
FROM checks;

CREATE OR REFRESH MATERIALIZED VIEW gold_product_pricing (
  sku                     COMMENT 'Product SKU.',
  product_name            COMMENT 'Product name.',
  brand                   COMMENT 'Brand.',
  category                COMMENT 'Category.',
  pack_size               COMMENT 'Pack size.',
  list_price_usd          COMMENT 'List price per pack in USD (same in all regions and channels).',
  list_price_ceiling_usd  COMMENT 'List price ceiling per pack for the category.',
  above_ceiling           COMMENT 'True when the list price is above the category ceiling.',
  ceiling_approval        COMMENT 'Whether a price above the ceiling was approved. Always unknown: the pricing approvals register is not in the documents or data. Never call an above-ceiling price a breach.',
  price_ending            COMMENT 'Last three characters of the list price, e.g. ".99".',
  price_ending_allowed    COMMENT 'True when the list price ends in .29, .49, .79 or .99, as the pricing guidelines require.',
  source_document         COMMENT 'Document that states the ceilings and price endings.',
  source_page             COMMENT 'Page of source_document.'
)
COMMENT 'Each product''s list price checked against its category''s list price ceiling and the allowed price endings in the pricing guidelines. Above the ceiling is allowed with Chief Commercial Officer approval, which cannot be checked.'
AS SELECT
  p.sku, p.product_name, p.brand, p.category, p.pack_size, p.list_price_usd,
  c.list_price_ceiling_usd,
  p.list_price_usd > c.list_price_ceiling_usd                                   AS above_ceiling,
  CASE WHEN p.list_price_usd > c.list_price_ceiling_usd
       THEN 'Unknown: the pricing approvals register is not available' END    AS ceiling_approval,
  right(CAST(p.list_price_usd AS STRING), 3)                                    AS price_ending,
  e.price_ending IS NOT NULL                                                    AS price_ending_allowed,
  c.source_document,
  c.source_page
FROM products p
JOIN ref_price_ceilings c ON p.category = c.category
LEFT JOIN ref_price_endings e ON right(CAST(p.list_price_usd AS STRING), 3) = e.price_ending;

CREATE OR REFRESH MATERIALIZED VIEW gold_rebate_quarterly (
  distributor_id         COMMENT 'Distributor ID. Only distributors with an agreement in the documents appear (Northline, D01).',
  distributor_name       COMMENT 'Distributor name.',
  fiscal_year            COMMENT 'Financial year.',
  fiscal_quarter         COMMENT 'Quarter 1-4.',
  quarter_label          COMMENT 'Readable quarter label, e.g. "Q2 FY2026".',
  qualifying_volume_usd  COMMENT 'Net revenue for every store the distributor supplies, including the Larkmoor Online orders it fulfils, in USD.',
  tier                   COMMENT 'Rebate tier reached (1-4).',
  rebate_rate_pct        COMMENT 'Rebate rate of the tier, applied to all qualifying volume.',
  rebate_usd             COMMENT 'Volume rebate earned for the quarter in USD.',
  source_document        COMMENT 'Agreement that states the tiers.',
  source_page            COMMENT 'Page of source_document.'
)
COMMENT 'Quarterly volume rebate each distributor earns under its distribution agreement. Qualifying volume includes Larkmoor Online orders the distributor fulfils. The tier rate applies to all volume, not only volume above the threshold.'
AS SELECT
  g.distributor_id, g.distributor_name, g.fiscal_year, g.fiscal_quarter, g.quarter_label,
  g.net_revenue_usd                                          AS qualifying_volume_usd,
  t.tier,
  t.rebate_rate_pct,
  ROUND(g.net_revenue_usd * t.rebate_rate_pct / 100, 2)      AS rebate_usd,
  t.source_document,
  t.source_page
FROM gold_distributor_quarterly g
JOIN ref_rebate_tiers t
  ON g.distributor_id = t.distributor_id
 AND g.net_revenue_usd >= t.min_volume_usd
 AND (t.max_volume_usd IS NULL OR g.net_revenue_usd < t.max_volume_usd);

CREATE OR REFRESH MATERIALIZED VIEW gold_product_allergens (
  sku              COMMENT 'Product SKU.',
  product_name     COMMENT 'Product name.',
  category         COMMENT 'Category.',
  allergen         COMMENT 'One major food allergen the product contains, e.g. Peanuts, Milk, Gluten, Soy, Tree nuts.',
  source_document  COMMENT 'Document that lists the allergens.',
  source_page      COMMENT 'Page of source_document.'
)
COMMENT 'One row per product and allergen it contains, from the product specification catalog. Products with no major allergens have no rows. "Products containing peanuts" = allergen = ''Peanuts''; join to gold_sales on sku for their revenue.'
AS SELECT p.sku, p.product_name, p.category, a.allergen, s.source_document, s.source_page
FROM ref_product_specs s
JOIN products p ON s.sku = p.sku
LATERAL VIEW explode(split(s.allergens, '; ')) a AS allergen
WHERE s.allergens <> 'None';

CREATE OR REFRESH MATERIALIZED VIEW gold_product_specs (
  sku              COMMENT 'Product SKU.',
  product_name     COMMENT 'Product name.',
  brand            COMMENT 'Brand.',
  category         COMMENT 'Category.',
  pack_size        COMMENT 'Pack size.',
  shelf_life_days  COMMENT 'Shelf life in days, counted from the date of manufacture.',
  allergens        COMMENT 'Major allergens, semicolon-separated, or "None".',
  storage          COMMENT 'Storage instructions.',
  units_per_case   COMMENT 'Units per case.',
  source_document  COMMENT 'Document that lists the specification.',
  source_page      COMMENT 'Page of source_document.'
)
COMMENT 'Product specification per product: shelf life, allergens, storage and units per case, from the product specification catalog.'
AS SELECT p.sku, p.product_name, p.brand, p.category, p.pack_size,
          s.shelf_life_days, s.allergens, s.storage, s.units_per_case, s.source_document, s.source_page
FROM products p
JOIN ref_product_specs s ON p.sku = s.sku;
