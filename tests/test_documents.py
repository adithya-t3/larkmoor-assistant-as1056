"""Static checks on document parsing, the AI Search index and the Genie Agent definition.
Run without a Databricks workspace."""
import csv
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS_SQL = (ROOT / "src" / "pipeline" / "transformations" / "07_documents.sql").read_text()
GENIE_DIR = ROOT / "src" / "genie"


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def bundle_catalog_schema() -> str:
    v = load(ROOT / "databricks.yml")["variables"]
    return f'{v["catalog"]["default"]}.{v["schema"]["default"]}'


# --- Document parsing -------------------------------------------------------------------------

def test_documents_list_covers_all_ten_pdfs():
    with open(ROOT / "src" / "pipeline" / "reference" / "ref_documents.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["document_file"][:2] for r in rows] == [f"{n:02d}" for n in range(1, 11)]
    for r in rows:
        assert r["document_title"].startswith(r["document_file"][:2] + " "), r


def test_document_titles_match_reference_citations():
    """A chunk and a ref_ table row citing the same document use the same title."""
    titles = {r["document_title"] for r in csv.DictReader(open(ROOT / "src/pipeline/reference/ref_documents.csv"))}
    for path in (ROOT / "src" / "pipeline" / "reference").glob("ref_*.csv"):
        if path.name == "ref_documents.csv":
            continue
        for row in csv.DictReader(open(path, newline="")):
            assert row["source_document"] in titles, f"{path.name}: {row['source_document']}"


def test_pipeline_reads_pdfs_from_configured_volume():
    conf = load(ROOT / "resources" / "larkmoor_pipeline.pipeline.yml")["resources"]["pipelines"]["larkmoor_pipeline"]["configuration"]
    assert conf["documents_path"] == "${var.documents_path}"
    assert "read_files('${documents_path}'" in DOCS_SQL
    assert "ai_parse_document(" in DOCS_SQL


def test_chunks_cite_document_and_page_and_feed_the_index():
    body = DOCS_SQL.split("MATERIALIZED VIEW doc_chunks", 1)[1]
    assert "'delta.enableChangeDataFeed' = 'true'" in body, "Delta Sync needs change data feed"
    for col in ("chunk_id", "source_document", "source_page", "section", "chunk_text"):
        assert re.search(rf"\bAS {col}\b", body), col
    assert "concat(document_title, ', page ', page" in body, "chunk text must start with title and page"


def test_page_furniture_is_left_out_of_chunks():
    assert "element_type NOT IN ('page_header', 'page_footer', 'page_number')" in DOCS_SQL


# --- AI Search index ---------------------------------------------------------------------------

def search() -> dict:
    return load(ROOT / "resources" / "doc_search.yml")["resources"]


def test_index_syncs_from_doc_chunks_with_hosted_embeddings():
    index = search()["vector_search_indexes"]["doc_chunks_index"]
    spec = index["delta_sync_index_spec"]
    assert index["index_type"] == "DELTA_SYNC"
    assert index["primary_key"] == "chunk_id"
    assert spec["source_table"].endswith(".doc_chunks")
    assert "resources.pipelines.larkmoor_pipeline" in spec["source_table"], "index must deploy after the pipeline"
    assert spec["pipeline_type"] == "TRIGGERED"
    assert spec["embedding_source_columns"] == [
        {"name": "chunk_text", "embedding_model_endpoint_name": "${var.embedding_model}"}]
    assert "columns_to_sync" not in spec, "the CLI would recreate the index on every deploy"


def test_search_endpoint_is_our_own():
    endpoint = search()["vector_search_endpoints"]["larkmoor_search"]
    assert "${var.schema}" in endpoint["name"]


def test_ci_syncs_index_after_the_pipeline_runs():
    script = "\n".join(load(ROOT / ".gitlab-ci.yml")["bundle_deploy"]["script"])
    normal = script.split("doc_chunks\" -o json", 1)[1].split("else", 1)[0]  # branch where doc_chunks exists
    assert normal.index("run_pipeline.sh") < normal.index(f'sync-index "{bundle_catalog_schema()}.doc_chunks_index"')
    assert f'tables exists "{bundle_catalog_schema()}.doc_chunks"' in script



def test_ci_runs_the_pipeline_through_the_retry_script():
    script = "\n".join(load(ROOT / ".gitlab-ci.yml")["bundle_deploy"]["script"])
    assert script.count("bash scripts/run_pipeline.sh workshop") == 2  # normal and fresh-setup branch
    runner = (ROOT / "scripts" / "run_pipeline.sh").read_text()
    assert "databricks bundle run larkmoor_pipeline" in runner
    assert "MAX_ATTEMPTS=3" in runner and '"IDLE"' in runner and '"COMPLETED"' in runner


# --- Genie Agent -------------------------------------------------------------------------------

def space() -> dict:
    return json.loads((GENIE_DIR / "larkmoor.geniespace.json").read_text())


def test_genie_json_is_up_to_date_with_its_builder():
    sys.path.insert(0, str(GENIE_DIR))
    import build_space
    assert space() == json.loads(json.dumps(build_space.build())), "run python3 src/genie/build_space.py"
    assert build_space.CATALOG_SCHEMA == bundle_catalog_schema()


def test_genie_space_follows_the_format_rules():
    s = space()
    assert s["version"] == 2
    hex32 = re.compile(r"[0-9a-f]{32}")
    groups = [s["config"]["sample_questions"], s["instructions"]["text_instructions"],
              s["instructions"]["example_question_sqls"], s["benchmarks"]["questions"]]
    for items in groups:
        item_ids = [i["id"] for i in items]
        assert all(hex32.fullmatch(i) for i in item_ids)
        assert item_ids == sorted(item_ids), "Genie rejects unsorted lists"
    tables = [t["identifier"] for t in s["data_sources"]["tables"]]
    assert tables == sorted(tables)
    question_ids = [i["id"] for i in s["config"]["sample_questions"] + s["benchmarks"]["questions"]]
    assert len(question_ids) == len(set(question_ids))
    assert len(s["instructions"]["text_instructions"]) == 1, "Genie allows one text instruction"
    for b in s["benchmarks"]["questions"]:
        assert len(b["answer"]) == 1 and b["answer"][0]["format"] == "SQL"


def test_genie_uses_the_nine_gold_tables_in_our_schema():
    tables = [t["identifier"] for t in space()["data_sources"]["tables"]]
    assert len(tables) == 9
    assert all(t.startswith(bundle_catalog_schema() + ".gold_") for t in tables)


def test_genie_has_examples_and_the_briefs_questions_as_benchmarks():
    s = space()
    assert len(s["instructions"]["example_question_sqls"]) == 8
    assert len(s["benchmarks"]["questions"]) == 8
    examples = {q["question"][0] for q in s["instructions"]["example_question_sqls"]}
    benchmarks = {q["question"][0] for q in s["benchmarks"]["questions"]}
    assert not examples & benchmarks, "a benchmark copied into the examples proves nothing"


def test_genie_resource_deploys_the_committed_space():
    genie = load(ROOT / "resources" / "larkmoor_genie.yml")["resources"]["genie_spaces"]["larkmoor_genie"]
    assert genie["warehouse_id"] == "${var.warehouse_id}"
    assert (ROOT / "resources" / genie["file_path"]).resolve() == (GENIE_DIR / "larkmoor.geniespace.json")
