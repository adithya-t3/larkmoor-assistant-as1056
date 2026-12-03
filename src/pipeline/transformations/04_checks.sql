-- check_source_row_counts: fails the pipeline update if any source table's row count
-- differs from the problem statement. That catches a wrong file, a wrong volume or a
-- partial load before Genie or the dashboard can answer from it.

CREATE OR REFRESH MATERIALIZED VIEW check_source_row_counts (
  CONSTRAINT sales_rows_match_brief        EXPECT (sales_rows = 165984)     ON VIOLATION FAIL UPDATE,
  CONSTRAINT products_rows_match_brief     EXPECT (products_rows = 40)      ON VIOLATION FAIL UPDATE,
  CONSTRAINT stores_rows_match_brief       EXPECT (stores_rows = 60)        ON VIOLATION FAIL UPDATE,
  CONSTRAINT promotions_rows_match_brief   EXPECT (promotions_rows = 134)   ON VIOLATION FAIL UPDATE,
  CONSTRAINT distributors_rows_match_brief EXPECT (distributors_rows = 6)   ON VIOLATION FAIL UPDATE
)
COMMENT 'Data check, not for questions: row counts of the five source tables, which must match the problem statement.'
AS SELECT
  (SELECT COUNT(*) FROM sales)        AS sales_rows,
  (SELECT COUNT(*) FROM products)     AS products_rows,
  (SELECT COUNT(*) FROM stores)       AS stores_rows,
  (SELECT COUNT(*) FROM promotions)   AS promotions_rows,
  (SELECT COUNT(*) FROM distributors) AS distributors_rows;
