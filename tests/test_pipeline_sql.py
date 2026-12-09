"""Static checks on the Lakeflow pipeline SQL. Run without a Databricks workspace."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "src" / "pipeline" / "transformations"

SOURCE_TABLES = {"products", "stores", "distributors", "promotions", "sales"}
GOLD_TABLES = {
    "gold_sales", "gold_revenue_quarterly", "gold_promotions", "gold_distributor_quarterly",
    "gold_promotion_compliance", "gold_product_pricing", "gold_rebate_quarterly",
    "gold_product_allergens", "gold_product_specs",
}
REFERENCE_TABLES = {"ref_promotion_limits", "ref_price_ceilings", "ref_price_endings", "ref_rebate_tiers", "ref_product_specs", "ref_documents"}
DOCUMENT_TABLES = {"doc_parsed", "doc_elements", "doc_chunks"}

MV_RE = re.compile(r"CREATE OR REFRESH (?:MATERIALIZED VIEW|STREAMING TABLE)\s+(\w+)", re.IGNORECASE)


def all_sql() -> str:
    return "\n".join(p.read_text() for p in sorted(SQL_DIR.glob("*.sql")))


def statements() -> dict[str, str]:
    """Map each table (materialized view or streaming table) name to its full statement text."""
    text = all_sql()
    parts = MV_RE.split(text)[1:]
    return {name: body for name, body in zip(parts[0::2], parts[1::2])}


CHECK_TABLES = {"check_source_row_counts", "check_documents_chunked"}
BRIEF_ROW_COUNTS = {"sales": 165984, "products": 40, "stores": 60, "promotions": 134, "distributors": 6}


def test_all_tables_defined_once():
    names = MV_RE.findall(all_sql())
    assert sorted(names) == sorted(SOURCE_TABLES | GOLD_TABLES | CHECK_TABLES | REFERENCE_TABLES | DOCUMENT_TABLES)


def test_policy_check_rows_cite_their_source():
    """Every policy-check table carries the document and page its rule came from."""
    for name in {"gold_promotion_compliance", "gold_product_pricing", "gold_rebate_quarterly",
                 "gold_product_allergens", "gold_product_specs"}:
        body = statements()[name]
        assert "source_document" in body and "source_page" in body, name


def test_compliance_checks_every_policy_rule():
    body = statements()["gold_promotion_compliance"]
    for rule in ("Maximum discount", "Maximum duration", "One promotion at a time", "Request at least 6 weeks ahead"):
        assert f"'{rule}'" in body, rule
    assert "'Cannot check'" in body, "the 6-week rule has no data and must say so"


def test_source_tables_fail_on_missing_key_columns():
    """A NULL key column usually means a column name doesn't match the CSV header."""
    for table in SOURCE_TABLES:
        body = statements()[table]
        assert re.search(r"EXPECT \(\w+ IS NOT NULL\) ON VIOLATION FAIL UPDATE", body), table


def test_row_counts_checked_against_brief():
    body = statements()["check_source_row_counts"]
    for table, rows in BRIEF_ROW_COUNTS.items():
        assert f"EXPECT ({table}_rows = {rows})" in body, table
        assert "ON VIOLATION FAIL UPDATE" in body


def test_sources_read_from_configured_volume():
    stmts = statements()
    for table in SOURCE_TABLES:
        assert f"'${{source_path}}/{table}.csv'" in stmts[table], table
    assert "/Volumes/" not in all_sql(), "volume path must come from the pipeline configuration"


def test_every_table_has_a_comment():
    for name, body in statements().items():
        assert re.search(r"^\s*COMMENT '", body, re.MULTILINE), f"{name} needs a table COMMENT for Genie"


def test_gold_column_lists_match_select():
    """Every column named in a gold table's column list appears in its query."""
    for name in GOLD_TABLES:
        body = statements()[name]
        header, _, query = body.partition("\nAS")
        columns = re.findall(r"^\s{2}(\w+)\s+COMMENT", header, re.MULTILINE)
        assert columns, f"{name} should document its columns"
        for col in columns:
            assert re.search(rf"\b{col}\b", query), f"{name}.{col} is documented but not selected"


def test_calendar_follows_week_start():
    """Weeks count in the month, quarter and year of week_start."""
    body = statements()["gold_sales"]
    assert "year(s.week_start)" in body
    assert "quarter(s.week_start)" in body
    assert "date_trunc('MONTH', s.week_start)" in body


def test_pdfs_are_parsed_with_up_to_three_attempts():
    """ai_parse_document fails pages transiently (9 Dec): retry within the query, keep no bad parse."""
    body = statements()["doc_parsed"]
    assert "STREAMING TABLE" not in all_sql()
    assert body.count("ai_parse_document(content, map('version', '2.0'))") == 3
    assert body.count("error_status::string IS NULL THEN") == 2
    assert "parse_error IS NULL) ON VIOLATION FAIL UPDATE" in body
    assert "FROM doc_parsed p" in statements()["doc_elements"]


def test_every_document_must_have_chunks():
    body = statements()["check_documents_chunked"]
    assert "EXPECT (chunks > 0) ON VIOLATION FAIL UPDATE" in body
    assert "FROM ref_documents d" in body and "LEFT JOIN doc_chunks" in body
