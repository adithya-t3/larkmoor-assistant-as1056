"""The AI/BI dashboard: src/dashboard/larkmoor.lvdash.json and resources/dashboard.yml."""
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DASH_DIR = ROOT / "src" / "dashboard"
sys.path.insert(0, str(DASH_DIR))

import build_dashboard  # noqa: E402

DASHBOARD = json.loads((DASH_DIR / "larkmoor.lvdash.json").read_text())
LAYOUT = DASHBOARD["pages"][0]["layout"]
WIDGETS = {item["widget"]["name"]: item["widget"] for item in LAYOUT}
RESOURCE = yaml.safe_load((ROOT / "resources" / "dashboard.yml").read_text())["resources"]["dashboards"]["larkmoor_dashboard"]
PIPELINE_SQL = "\n".join(p.read_text() for p in (ROOT / "src" / "pipeline" / "transformations").glob("*.sql"))


def dataset_sql(name: str) -> str:
    return "".join(next(d for d in DASHBOARD["datasets"] if d["name"] == name)["queryLines"])


def output_columns(sql: str) -> set[str]:
    """Columns of the final SELECT: the alias after AS, else the last identifier of each item."""
    final = sql[sql.rindex("SELECT") + len("SELECT"):sql.rindex("FROM")]
    cols = set()
    for item in re.split(r",\s*\n", final.strip()):
        alias = re.search(r"\bAS\s+(\w+)\s*$", item.strip(), re.IGNORECASE)
        cols.add(alias.group(1) if alias else re.findall(r"\w+", item)[-1])
    return cols


def test_committed_json_matches_the_builder():
    assert DASHBOARD == json.loads(json.dumps(build_dashboard.build())), "run python3 src/dashboard/build_dashboard.py"


def test_brief_net_revenue_by_quarter_region_and_category():
    """Brief, section 4.6: net revenue by quarter, region and category."""
    def bar(name):
        enc = WIDGETS[name]["spec"]["encodings"]
        return enc["x"]["fieldName"], enc["y"]["fieldName"], enc["color"]["fieldName"]
    assert bar("revenue_by_quarter_region") == ("quarter", "sum(net_revenue_usd)", "region")
    assert bar("revenue_by_quarter_category") == ("quarter", "sum(net_revenue_usd)", "category")


def test_quarter_axes_are_categorical_in_time_order():
    for name, widget in WIDGETS.items():
        if widget.get("spec", {}).get("widgetType") == "bar":
            assert widget["spec"]["encodings"]["x"]["scale"] == {"type": "categorical", "sort": {"by": "natural-order"}}, name


def test_brief_promotion_activity_and_filters():
    promo_widgets = [w for w in WIDGETS.values() if any(q["query"]["datasetName"] == "promotions" for q in w.get("queries", []))]
    assert len(promo_widgets) >= 3
    filters = [w for w in WIDGETS.values() if w.get("spec", {}).get("widgetType", "").startswith("filter")]
    assert {w["name"] for w in filters} >= {"filter_fiscal_year", "filter_region", "filter_category"}


def test_every_widget_field_is_a_dataset_column():
    columns = {d["name"]: output_columns(dataset_sql(d["name"])) for d in DASHBOARD["datasets"]}
    assert "breach_detail" in columns["promotions"] and "quarter" in columns["revenue"]
    for widget in WIDGETS.values():
        for q in widget.get("queries", []):
            for f in q["query"]["fields"]:
                for col in re.findall(r"`(\w+)`", f["expression"]):
                    assert col in columns[q["query"]["datasetName"]], (widget["name"], col)


def test_encodings_name_the_query_fields():
    for widget in WIDGETS.values():
        spec = widget.get("spec")
        if not spec:
            continue
        names = {f["name"] for q in widget["queries"] for f in q["query"]["fields"]}
        enc = spec["encodings"]
        used = [e["fieldName"] for e in enc.get("columns", []) + enc.get("fields", [])]
        used += [v["fieldName"] for k, v in enc.items() if isinstance(v, dict)]
        assert set(used) <= names, widget["name"]
        query_names = {q["name"] for q in widget["queries"]}
        assert {e["queryName"] for e in enc.get("fields", [])} <= query_names


def test_datasets_read_gold_tables_from_the_pipeline_unqualified():
    for d in DASHBOARD["datasets"]:
        sql = dataset_sql(d["name"])
        for table in re.findall(r"\b(?:FROM|JOIN)\s+([\w.`]+)", sql, re.IGNORECASE):
            if table in ("checks",):
                continue
            assert "." not in table, "the bundle sets catalog and schema (dataset_catalog, dataset_schema)"
            assert table.startswith("gold_") and f"MATERIALIZED VIEW {table} " in PIPELINE_SQL, table


def test_widgets_fit_the_page_and_dont_overlap():
    cells = {}
    for item in LAYOUT:
        p = item["position"]
        assert p["x"] >= 0 and p["x"] + p["width"] <= 6, item["widget"]["name"]
        for x in range(p["x"], p["x"] + p["width"]):
            for y in range(p["y"], p["y"] + p["height"]):
                assert (x, y) not in cells, (item["widget"]["name"], cells.get((x, y)))
                cells[(x, y)] = item["widget"]["name"]


def test_bundle_deploys_the_dashboard_for_reviewers():
    assert (ROOT / "resources" / RESOURCE["file_path"]).resolve() == DASH_DIR / "larkmoor.lvdash.json"
    assert RESOURCE["warehouse_id"] == "${var.warehouse_id}"
    assert RESOURCE["dataset_catalog"] == "${var.catalog}" and RESOURCE["dataset_schema"] == "${var.schema}"
    assert RESOURCE["embed_credentials"] is True
    assert {"group_name": "${var.reviewers_group}", "level": "CAN_RUN"} in RESOURCE["permissions"]
