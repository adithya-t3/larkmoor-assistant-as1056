"""Static checks on the policy-rule reference CSVs (ADR 0001). Run without a Databricks workspace."""
import csv
import re
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REF_DIR = ROOT / "src" / "pipeline" / "reference"
CATEGORIES = {"Snacks", "Beverages", "Breakfast", "Sauces & Spreads"}
ALLERGENS = {"Milk", "Peanuts", "Soy", "Gluten", "Tree nuts"}


def rows(name: str) -> list[dict]:
    with open(REF_DIR / name, newline="") as f:
        return list(csv.DictReader(f))


def test_every_reference_row_cites_a_document_page():
    for path in REF_DIR.glob("ref_*.csv"):
        if path.name == "ref_documents.csv":  # the list of documents itself
            continue
        for row in rows(path.name):
            assert re.fullmatch(r"\d{2} .+", row["source_document"]), f"{path.name}: {row}"
            assert row["source_page"].isdigit(), f"{path.name}: {row}"


def test_every_reference_csv_is_loaded_by_the_pipeline_and_back():
    sql = "\n".join(p.read_text() for p in (ROOT / "src" / "pipeline" / "transformations").glob("*.sql"))
    loaded = set(re.findall(r"\$\{reference_path\}/(\w+\.csv)", sql))
    assert loaded == {p.name for p in REF_DIR.glob("*.csv")}


def test_pipeline_knows_where_reference_files_are():
    cfg = yaml.safe_load((ROOT / "resources" / "larkmoor_pipeline.pipeline.yml").read_text())
    conf = cfg["resources"]["pipelines"]["larkmoor_pipeline"]["configuration"]
    assert conf["reference_path"] == "${workspace.file_path}/src/pipeline/reference"


def test_reference_csvs_are_not_gitignored():
    assert "!src/pipeline/reference/*.csv" in (ROOT / ".gitignore").read_text().splitlines()


def test_promotion_limits_cover_each_category_once():
    limits = rows("ref_promotion_limits.csv")
    assert sorted(r["category"] for r in limits) == sorted(CATEGORIES)
    assert all(r["max_duration_days"] == "28" for r in limits), "policy 3.2: 4 weeks"


def test_price_ceilings_cover_each_category_once():
    assert sorted(r["category"] for r in rows("ref_price_ceilings.csv")) == sorted(CATEGORIES)


def test_rebate_tiers_are_contiguous_and_rising():
    tiers = sorted(rows("ref_rebate_tiers.csv"), key=lambda r: int(r["tier"]))
    assert tiers[0]["min_volume_usd"] == "0"
    assert tiers[-1]["max_volume_usd"] == "", "top tier has no upper bound"
    for lower, upper in zip(tiers, tiers[1:]):
        assert lower["max_volume_usd"] == upper["min_volume_usd"], "a gap or overlap between tiers"
        assert Decimal(lower["rebate_rate_pct"]) < Decimal(upper["rebate_rate_pct"])


def test_product_specs_cover_all_40_products_once():
    specs = rows("ref_product_specs.csv")
    skus = [r["sku"] for r in specs]
    assert len(skus) == 40 and len(set(skus)) == 40
    assert all(re.fullmatch(r"LM-(SN|BV|BK|SS)-\d{2}", s) for s in skus)
    for r in specs:
        assert int(r["shelf_life_days"]) > 0
        listed = set(r["allergens"].split("; "))
        assert listed == {"None"} or listed <= ALLERGENS, r


def test_peanut_products_match_the_catalog():
    peanuts = {r["sku"] for r in rows("ref_product_specs.csv") if "Peanuts" in r["allergens"].split("; ")}
    assert peanuts == {"LM-SN-08", "LM-SN-11", "LM-BK-05", "LM-SS-04", "LM-SS-05"}
