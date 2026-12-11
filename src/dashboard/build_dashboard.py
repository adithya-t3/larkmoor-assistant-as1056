"""Builds larkmoor.lvdash.json, the AI/BI dashboard the bundle deploys (resources/dashboard.yml).

The brief asks for net revenue by quarter, region and category, promotion activity, and at least
one filter. Edit the datasets and widgets below, then run `python3 src/dashboard/build_dashboard.py`
and commit both files. tests/test_dashboard.py checks the committed JSON matches this script.

Table names are unqualified: the bundle sets the dashboard's default catalog and schema
(dataset_catalog, dataset_schema), so the same file works for any participant schema.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "larkmoor.lvdash.json"

# Quarter labels sort in time order as text ("FY2025 Q4" < "FY2026 Q1"); the gold tables'
# quarter_label ("Q1 FY2026") would sort Q1 FY2025 next to Q1 FY2026 on a chart axis.
DATASETS = {
    "revenue": {
        "displayName": "Net revenue by quarter",
        "sql": """
SELECT
  fiscal_year,
  concat('FY', fiscal_year, ' Q', fiscal_quarter) AS quarter,
  region,
  category,
  channel,
  units,
  net_revenue_usd,
  promo_net_revenue_usd,
  discount_usd
FROM gold_revenue_quarterly
""",
    },
    "promotions": {
        "displayName": "Promotions and policy checks",
        "sql": """
WITH checks AS (
  SELECT
    promo_id,
    COUNT_IF(result = 'Breach') AS breaches,
    concat_ws('; ', collect_list(CASE WHEN result = 'Breach' THEN detail END)) AS breach_detail
  FROM gold_promotion_compliance
  GROUP BY promo_id
)
SELECT
  p.start_fiscal_year AS fiscal_year,
  concat('FY', p.start_fiscal_year, ' Q', p.start_fiscal_quarter) AS quarter,
  p.region,
  p.category,
  p.promo_id,
  p.product_name,
  p.mechanic,
  p.discount_pct,
  p.duration_days,
  p.start_date,
  p.net_revenue_usd,
  p.discount_usd,
  CASE WHEN c.breaches > 0 THEN 'Breach' ELSE 'No breach found' END AS policy_check,
  c.breaches,
  c.breach_detail
FROM gold_promotions p
LEFT JOIN checks c USING (promo_id)
""",
    },
}

# Filters apply to every dataset that has the field. Channel is on sales only: promotions
# run in a region, not a channel. Policy check is on promotions only.
FILTERS = [
    ("fiscal_year", "Financial year", ["revenue", "promotions"]),
    ("region", "Region", ["revenue", "promotions"]),
    ("category", "Category", ["revenue", "promotions"]),
    ("channel", "Channel", ["revenue"]),
    ("policy_check", "Policy check", ["promotions"]),
]

INTRO = [
    "# Larkmoor Foods: net revenue and promotions",
    "Net revenue is gross revenue minus promotional discount, in USD. The financial year is the "
    "calendar year (Q2 = April to June). Promotions count in the quarter they start. A breach is a "
    "promotion that broke the trade promotion policy (02 Trade promotion policy, page 2); the rule "
    "that promotions be requested 6 weeks ahead can't be checked, as the data has no request dates.",
]


def field(name: str, expression: str | None = None) -> dict:
    return {"name": name, "expression": expression or f"`{name}`"}


def total(column: str) -> dict:
    return field(f"sum({column})", f"SUM(`{column}`)")


def widget(name: str, dataset: str, fields: list, spec: dict, position: tuple, disaggregated=False) -> dict:
    x, y, width, height = position
    return {
        "widget": {
            "name": name,
            "queries": [{"name": "main_query", "query": {
                "datasetName": dataset, "fields": fields, "disaggregated": disaggregated}}],
            "spec": spec,
        },
        "position": {"x": x, "y": y, "width": width, "height": height},
    }


def frame(title: str, description: str | None = None) -> dict:
    out = {"showTitle": True, "title": title}
    if description:
        out.update(showDescription=True, description=description)
    return out


def counter(name, dataset, value_field, title, position):
    return widget(name, dataset, [value_field], {
        "version": 2, "widgetType": "counter",
        "encodings": {"value": {"fieldName": value_field["name"], "displayName": title}},
        "frame": frame(title),
    }, position)


def bar(name, dataset, x, y, color, title, position, x_title, y_title, color_title, description=None):
    return widget(name, dataset, [field(x), y, field(color)], {
        "version": 3, "widgetType": "bar",
        "encodings": {
            # Text labels need a categorical axis; "ordinal" stacked every quarter into one bar
            # (11 Dec). Natural order keeps "FY2025 Q1" ... "FY2026 Q3" in time order.
            "x": {"fieldName": x, "scale": {"type": "categorical", "sort": {"by": "natural-order"}},
                  "displayName": x_title},
            "y": {"fieldName": y["name"], "scale": {"type": "quantitative"}, "displayName": y_title},
            "color": {"fieldName": color, "scale": {"type": "categorical"}, "displayName": color_title},
        },
        "frame": frame(title, description),
    }, position)


def filter_widget(column: str, title: str, datasets: list, position) -> dict:
    x, y, width, height = position
    queries = [{"name": f"{ds}_{column}", "query": {
        "datasetName": ds, "fields": [field(column)], "disaggregated": False}} for ds in datasets]
    return {
        "widget": {
            "name": f"filter_{column}",
            "queries": queries,
            "spec": {
                "version": 2, "widgetType": "filter-multi-select",
                "encodings": {"fields": [
                    {"fieldName": column, "displayName": title, "queryName": q["name"]} for q in queries]},
                "frame": frame(title),
            },
        },
        "position": {"x": x, "y": y, "width": width, "height": height},
    }


def text(name: str, lines: list, position) -> dict:
    x, y, width, height = position
    return {"widget": {"name": name, "multilineTextboxSpec": {"lines": [l + "\n" for l in lines]}},
            "position": {"x": x, "y": y, "width": width, "height": height}}


BREACH_COLUMNS = [
    ("promo_id", "Promotion"), ("quarter", "Start quarter"), ("product_name", "Product"),
    ("category", "Category"), ("region", "Region"), ("mechanic", "Mechanic"),
    ("discount_pct", "Discount %"), ("duration_days", "Days"), ("policy_check", "Policy check"),
    ("breach_detail", "Rule broken"), ("net_revenue_usd", "Net revenue (USD)"),
]


def layout() -> list:
    """The page is 6 columns wide; y counts rows from the top."""
    items = [text("intro", INTRO, (0, 0, 6, 3))]
    for i, (column, title, datasets) in enumerate(FILTERS):
        # 5 filters across 6 columns: category is widest ("Sauces & Spreads").
        x, width = [(0, 1), (1, 1), (2, 2), (4, 1), (5, 1)][i]
        items.append(filter_widget(column, title, datasets, (x, 3, width, 1)))
    items += [
        counter("kpi_net_revenue", "revenue", total("net_revenue_usd"), "Net revenue (USD)", (0, 4, 2, 3)),
        counter("kpi_promo_net_revenue", "revenue", total("promo_net_revenue_usd"),
                "Net revenue on promotion (USD)", (2, 4, 2, 3)),
        counter("kpi_promotions", "promotions", field("count(promo_id)", "COUNT(`promo_id`)"),
                "Promotions started", (4, 4, 1, 3)),
        counter("kpi_breaches", "promotions", total("breaches"), "Policy breaches", (5, 4, 1, 3)),
        bar("revenue_by_quarter_category", "revenue", "quarter", total("net_revenue_usd"), "category",
            "Net revenue by quarter and category", (0, 7, 3, 7), "Quarter", "Net revenue (USD)", "Category"),
        bar("revenue_by_quarter_region", "revenue", "quarter", total("net_revenue_usd"), "region",
            "Net revenue by quarter and region", (3, 7, 3, 7), "Quarter", "Net revenue (USD)", "Region"),
        bar("promotions_by_quarter", "promotions", "quarter", field("count(promo_id)", "COUNT(`promo_id`)"),
            "mechanic", "Promotions started by quarter", (0, 14, 3, 7), "Quarter", "Promotions",
            "Mechanic"),
        bar("promo_revenue_by_quarter", "promotions", "quarter", total("net_revenue_usd"), "policy_check",
            "Net revenue under promotions, by policy check", (3, 14, 3, 7), "Quarter",
            "Net revenue (USD)", "Policy check",
            "Breach: the promotion broke the trade promotion policy (02 Trade promotion policy, page 2)."),
        widget("promotions_table", "promotions", [field(c) for c, _ in BREACH_COLUMNS], {
            "version": 2, "widgetType": "table",
            "encodings": {"columns": [{"fieldName": c, "displayName": t} for c, t in BREACH_COLUMNS]},
            "frame": frame("Promotions and policy checks",
                           "Filter Policy check to Breach to list the promotions that broke the policy."),
        }, (0, 21, 6, 9), disaggregated=True),
    ]
    return items


def build() -> dict:
    return {
        "datasets": [
            {"name": name, "displayName": ds["displayName"],
             "queryLines": [line + "\n" for line in ds["sql"].strip().splitlines()]}
            for name, ds in DATASETS.items()
        ],
        "pages": [{
            "name": "overview",
            "displayName": "Net revenue and promotions",
            "pageType": "PAGE_TYPE_CANVAS",
            "layout": layout(),
        }],
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=2) + "\n")
    print(f"wrote {OUT}")
