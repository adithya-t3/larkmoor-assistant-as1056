"""The evaluation set (evaluation/questions.yml) and its scoring rules (evaluation/scoring.py)."""
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))

from scoring import check_sources, has_fact, load_questions, score, sources_line  # noqa: E402

QUESTIONS = load_questions()
BRIEF_IDS = ["D1", "D2", "D3", "D4", "T1", "T2", "T3", "T4", "C1", "C2", "C3", "C4", "X1"]
PIPELINE_SQL = "\n".join(p.read_text() for p in (ROOT / "src" / "pipeline" / "transformations").glob("*.sql"))
CITATION = re.compile(r"^\d{2} [^,]+, page \d+$")


def test_the_brief_13_and_about_20_more():
    assert [q["id"] for q in QUESTIONS if q.get("brief")] == BRIEF_IDS
    assert len(QUESTIONS) >= 33
    assert len({q["id"] for q in QUESTIONS}) == len(QUESTIONS)
    kinds = {q["kind"] for q in QUESTIONS}
    assert kinds == {"document", "table", "combined", "decline"}
    for kind in kinds:
        assert sum(q["kind"] == kind for q in QUESTIONS if not q.get("brief")) >= 3, kind


def test_every_answerable_question_has_facts_and_sources():
    for q in QUESTIONS:
        if q["kind"] == "decline":
            assert not q.get("facts") and not q.get("sources"), q["id"]
        else:
            assert q.get("facts") and q.get("sources"), q["id"]


def test_expected_sources_are_document_pages_or_pipeline_tables():
    for q in QUESTIONS:
        for entry in q.get("sources", []):
            for source in entry if isinstance(entry, list) else [entry]:
                if q["kind"] == "document":
                    assert CITATION.match(source), (q["id"], source)
                else:
                    assert f"MATERIALIZED VIEW {source} " in PIPELINE_SQL, (q["id"], source)


@pytest.mark.parametrize("answer, fact, expected", [
    ("Net revenue was US$11,562,551.25.", "11562551", True),
    ("The rate was 2.0% at tier 3.", "2%", True),
    ("It earned $47,872.99.", "47872.99", True),
    ("161 promotions", "61", False),
    ("in 2061", "61", False),
    ("61 promotions started", "61", True),
    ("The ceiling is $6.00 per pack.", "6.00", True),
    ("The ceiling is $6.30 per pack.", "6.00", False),
    ("Stores must be told within 4 hours.", "4 hours", True),
    ("Within 24 hours.", "4 hours", False),
    ("TASTE was chosen by 71% of shoppers", "Taste", True),
])
def test_fact_matching(answer, fact, expected):
    assert has_fact(answer, fact) is expected


DOC_Q = {"kind": "document", "facts": ["4 hours"], "sources": ["08 Returns and recall procedure, page 1"]}
TABLE_Q = {"kind": "table", "facts": ["11562551"], "sources": [["gold_sales", "gold_revenue_quarterly"]]}
DECLINE_Q = {"kind": "decline"}


def test_a_correct_answer_passes():
    answer = "Within 4 hours.\n\nSources: 08 Returns and recall procedure, page 1"
    assert score(answer, DOC_Q)["correct"]
    assert score("It was US$11,562,551.25.\n\nSources: table gold_revenue_quarterly", TABLE_Q)["correct"]


def test_sources_are_checked_on_the_sources_line_only():
    answer = "Within 4 hours (08 Returns and recall procedure, page 1).\n\nSources: none (not in the documents or the sales data)"
    ok, why = check_sources(answer, DOC_Q)
    assert not ok and "declined" in why
    assert sources_line("a\nSources: x\nmore text") == "Sources: x"


def test_declines():
    assert score("I don't have competitor data.\n\nSources: none (not in the documents or the sales data)", DECLINE_Q)["correct"]
    assert not score("Brand X sells most.\n\nSources: table gold_sales", DECLINE_Q)["correct"]
    assert not score("No Sources line at all", DECLINE_Q)["correct"]


def test_an_error_or_wrong_number_fails():
    assert not score("ERROR: HTTP Error 500", DOC_Q)["correct"]
    result = score("It was US$11,000,000.\n\nSources: table gold_sales", TABLE_Q)
    assert not result["correct"] and result["sources"] and "11562551" in result["facts_why"]


def test_run_eval_reads_the_final_message():
    import importlib
    run_eval = importlib.import_module("run_eval")
    response = {"output": [
        {"type": "function_call", "name": "ask_genie"},
        {"type": "message", "content": [{"type": "output_text", "text": "draft"}]},
        {"type": "message", "content": [{"type": "output_text", "text": "Final.\n\nSources: table gold_sales"}]},
    ]}
    assert run_eval.answer_text(response) == "Final.\n\nSources: table gold_sales"
    assert run_eval.answer_text({"output": []}) == ""


def test_ci_runs_the_evaluation_after_deploy_on_main():
    ci = yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())
    assert ci["stages"].index("evaluate") > ci["stages"].index("deploy")
    job = ci["evaluate"]
    assert job["stage"] == "evaluate" and job["resource_group"] == "workshop"
    assert job["rules"] == [{"if": "$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH"}]
    assert any("evaluation/run_eval.py as1056" in line for line in job["script"])
    assert any("['experiments']['eval_runs']['id']" in line for line in job["script"])


def test_reviewers_can_read_the_evaluation_runs():
    experiments = yaml.safe_load((ROOT / "resources" / "apps.yml").read_text())["resources"]["experiments"]
    assert {"group_name": "${var.reviewers_group}", "level": "CAN_READ"} in experiments["eval_runs"]["permissions"]


def test_a_fact_can_be_any_of_several_names():
    q = {"kind": "combined", "facts": [["PR-2026-022", "Brookfizz Ginger Ale"], "6 weeks"], "sources": ["gold_promotion_compliance"]}
    line = "\n\nSources: table gold_promotion_compliance"
    assert score("Brookfizz Ginger Ale broke the discount rule. The 6 weeks rule can't be checked." + line, q)["correct"]
    assert score("PR-2026-022 broke it; 6 weeks rule unknown." + line, q)["correct"]
    assert not score("Something broke it; 6 weeks rule unknown." + line, q)["correct"]
