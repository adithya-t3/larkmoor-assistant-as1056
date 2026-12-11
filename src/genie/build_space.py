"""Builds larkmoor.geniespace.json, the Genie Agent definition the bundle deploys.

Edit the lists below, then run `python3 src/genie/build_space.py` and commit both files.
Genie rejects a space whose IDs aren't 32-character lowercase hex or whose lists aren't
sorted, so this script makes the IDs and does the sorting. tests/test_genie.py checks the
committed JSON matches this script.
"""
import json
from pathlib import Path

CATALOG_SCHEMA = "ai_workshop.as1056"
HERE = Path(__file__).resolve().parent
OUT = HERE / "larkmoor.geniespace.json"

# The 9 gold tables (round 5, Q5). Column descriptions come from the tables' own comments.
TABLES = [
    "gold_distributor_quarterly", "gold_product_allergens", "gold_product_pricing",
    "gold_product_specs", "gold_promotion_compliance", "gold_promotions",
    "gold_rebate_quarterly", "gold_revenue_quarterly", "gold_sales",
]

# Genie allows one text instruction. It restates the glossary and src/apps/chat/agent_server/answer_rules.md.
INSTRUCTION = """\
You answer questions about Larkmoor Foods' sales, promotions, prices and products.

Terms
- Revenue means net revenue (net_revenue_usd = gross revenue minus promotional discount) unless the user says gross.
- The financial year is the calendar year: FY2026 = 2026. Q1 = Jan-Mar, Q2 = Apr-Jun, Q3 = Jul-Sep, Q4 = Oct-Dec.
- A sales week counts in the month, quarter and year of its week_start (the Monday). Filter on fiscal_year, fiscal_quarter or month_start, never on dates inside the week.
- Channel is Retail (57 partner stores) or E-commerce (3 Larkmoor Online stores, one per region). Larkmoor Online counts as one store; the three rows are its regional records.
- Product names in gold_sales have no pack size; pack_size is a separate column. Match names with ILIKE when the user gives part of a name.

Policy questions
- "Broke the policy" or "breach" means gold_promotion_compliance rows with result = 'Breach'. A breach is reported in the quarter the promotion started (start_fiscal_year, start_fiscal_quarter).
- The 6-week request rule is always 'Cannot check': the data has no request dates. Say so rather than calling anything a breach of it.
- A product above its category's list price ceiling is allowed with written approval, and the approvals aren't in the data. Say "above the ceiling, approval unknown", never "breach".
- Volume rebates come from gold_rebate_quarterly. Only Northline Distribution (D01) has an agreement; for any other distributor say there is no agreement in the documents.

Answers
- When a result row has source_document and source_page, give them so the user can check the page.
- Show money as US dollars with two decimals, and give the period you used.
- The data covers Larkmoor's own sales only. There is no competitor, market share, cost or margin data: say so rather than guessing.
- The sales data runs from the week of 6 January 2025 to the week of 28 September 2026 (FY2025 Q1 to FY2026 Q3). For a period outside that range, say the data doesn't cover it. Never return 0 for such a period, and never COALESCE an empty result to 0: no rows means no data, not zero sales.
"""

# 8 example questions with SQL (round 5, Q5). They avoid the brief's own questions, which are benchmarks.
EXAMPLES = [
    ("What was net revenue in Q3 FY2026?", """\
SELECT SUM(net_revenue_usd) AS net_revenue_usd
FROM {s}.gold_sales
WHERE fiscal_year = 2026 AND fiscal_quarter = 3"""),
    ("Net revenue by region in FY2026, highest first", """\
SELECT region, SUM(net_revenue_usd) AS net_revenue_usd
FROM {s}.gold_sales
WHERE fiscal_year = 2026
GROUP BY region
ORDER BY net_revenue_usd DESC"""),
    ("How many units of Brookfizz Raspberry Lime did the North sell in March 2026?", """\
SELECT product_name, pack_size, SUM(units) AS units
FROM {s}.gold_sales
WHERE product_name ILIKE '%Brookfizz Raspberry Lime%'
  AND region = 'North'
  AND month_start = DATE'2026-03-01'
GROUP BY product_name, pack_size"""),
    ("Top 5 products by net revenue in Q3 FY2026", """\
SELECT sku, product_name, pack_size, SUM(net_revenue_usd) AS net_revenue_usd
FROM {s}.gold_sales
WHERE fiscal_year = 2026 AND fiscal_quarter = 3
GROUP BY sku, product_name, pack_size
ORDER BY net_revenue_usd DESC
LIMIT 5"""),
    ("Which promotions that started in Q3 FY2026 broke the trade promotion policy?", """\
SELECT promo_id, product_name, region, start_date, end_date, rule, detail, source_document, source_page
FROM {s}.gold_promotion_compliance
WHERE start_fiscal_year = 2026 AND start_fiscal_quarter = 3
  AND result = 'Breach'
ORDER BY promo_id, rule"""),
    ("Net revenue from products containing milk in Q3 FY2026", """\
SELECT SUM(s.net_revenue_usd) AS net_revenue_usd
FROM {s}.gold_sales s
WHERE s.fiscal_year = 2026 AND s.fiscal_quarter = 3
  AND s.sku IN (SELECT sku FROM {s}.gold_product_allergens WHERE allergen = 'Milk')"""),
    ("Which products are listed above their category's price ceiling?", """\
SELECT sku, product_name, category, list_price_usd, list_price_ceiling_usd, ceiling_approval, source_document, source_page
FROM {s}.gold_product_pricing
WHERE above_ceiling
ORDER BY category, sku"""),
    ("What volume rebate did Northline earn in each quarter of FY2025?", """\
SELECT quarter_label, qualifying_volume_usd, tier, rebate_rate_pct, rebate_usd, source_document, source_page
FROM {s}.gold_rebate_quarterly
WHERE distributor_id = 'D01' AND fiscal_year = 2025
ORDER BY fiscal_quarter"""),
]

# Benchmarks: the brief's table (T1-T4) and combined (C1-C4) questions, with SQL that gives the
# expected answers in docs/findings-documents-and-data.md.
BENCHMARKS = [
    ("What was net revenue in Q2 FY2026?", """\
SELECT SUM(net_revenue_usd) AS net_revenue_usd
FROM {s}.gold_sales
WHERE fiscal_year = 2026 AND fiscal_quarter = 2"""),
    ("Which region had the highest net revenue in FY2025?", """\
SELECT region, SUM(net_revenue_usd) AS net_revenue_usd
FROM {s}.gold_sales
WHERE fiscal_year = 2025
GROUP BY region
ORDER BY net_revenue_usd DESC
LIMIT 1"""),
    ("How many units of Kettlebright Sea Salt Kettle Chips 150 g were sold in the West in August 2026?", """\
SELECT SUM(units) AS units
FROM {s}.gold_sales
WHERE product_name = 'Kettlebright Sea Salt Kettle Chips' AND pack_size = '150 g'
  AND region = 'West'
  AND month_start = DATE'2026-08-01'"""),
    ("What were the top 3 products by net revenue in Q1 FY2026?", """\
SELECT sku, product_name, pack_size, SUM(net_revenue_usd) AS net_revenue_usd
FROM {s}.gold_sales
WHERE fiscal_year = 2026 AND fiscal_quarter = 1
GROUP BY sku, product_name, pack_size
ORDER BY net_revenue_usd DESC
LIMIT 3"""),
    ("Which promotions that started in Q2 FY2026 broke the trade promotion policy?", """\
SELECT promo_id, rule, detail
FROM {s}.gold_promotion_compliance
WHERE start_fiscal_year = 2026 AND start_fiscal_quarter = 2
  AND result = 'Breach'
ORDER BY promo_id"""),
    ("What was net revenue from products containing peanuts in Q2 FY2026?", """\
SELECT SUM(net_revenue_usd) AS net_revenue_usd
FROM {s}.gold_sales
WHERE fiscal_year = 2026 AND fiscal_quarter = 2
  AND sku IN (SELECT sku FROM {s}.gold_product_allergens WHERE allergen = 'Peanuts')"""),
    ("Which products are listed above their category's list price ceiling?", """\
SELECT sku, product_name, list_price_usd, list_price_ceiling_usd
FROM {s}.gold_product_pricing
WHERE above_ceiling
ORDER BY sku"""),
    ("What volume rebate did Northline earn in Q2 FY2026?", """\
SELECT qualifying_volume_usd, rebate_rate_pct, rebate_usd
FROM {s}.gold_rebate_quarterly
WHERE distributor_id = 'D01' AND fiscal_year = 2026 AND fiscal_quarter = 2"""),
]

SAMPLE_QUESTIONS = [
    "What was net revenue by quarter in FY2026?",
    "Which promotions broke the trade promotion policy in Q3 FY2026?",
    "Which products contain peanuts?",
    "What rebate did Northline earn last quarter?",
]


def ids(prefix: str):
    """Sequential 32-character lowercase hex IDs; the prefix keeps each list's IDs apart."""
    n = 0
    while True:
        n += 1
        yield f"{prefix}{n:0{32 - len(prefix)}x}"


def sql_lines(sql: str) -> list[str]:
    lines = sql.format(s=CATALOG_SCHEMA).split("\n")
    return [line + "\n" for line in lines[:-1]] + [lines[-1]]


def build() -> dict:
    q_ids, i_ids = ids("a1"), ids("b2")
    return {
        "version": 2,
        "config": {
            "sample_questions": [{"id": next(q_ids), "question": [q]} for q in SAMPLE_QUESTIONS],
        },
        "data_sources": {
            "tables": [{"identifier": f"{CATALOG_SCHEMA}.{t}"} for t in sorted(TABLES)],
        },
        "instructions": {
            "text_instructions": [{"id": next(i_ids), "content": [INSTRUCTION]}],
            "example_question_sqls": [
                {"id": next(i_ids), "question": [q], "sql": sql_lines(sql)} for q, sql in EXAMPLES
            ],
        },
        "benchmarks": {
            "questions": [
                {"id": next(q_ids), "question": [q], "answer": [{"format": "SQL", "content": sql_lines(sql)}]}
                for q, sql in BENCHMARKS
            ],
        },
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=2) + "\n")
    print(f"wrote {OUT}")
