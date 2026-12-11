"""The chatbot's Sources line is built in code from the tool results (agent_server/sources.py)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "apps" / "chat"))

from agent_server.sources import NONE_LINE, parse_tool_output, sources_line, with_sources  # noqa: E402


def mcp(result: dict) -> str:
    """A tool result as the Agents SDK hands it on: the MCP text content, JSON-encoded."""
    return json.dumps({"type": "text", "text": json.dumps(result), "annotations": None})


RECALL = mcp({"query": "Class I recall", "results": [
    {"source": "08 Returns and recall procedure, page 1", "text": "Class I ... Notify stores and distributors within 4 hours"},
    {"source": "08 Returns and recall procedure, page 1", "text": "Distributors report stock on hand within 24 hours."},
]})
DISCOUNT = mcp({"query": "maximum discount snacks", "results": [
    {"source": "06 Snacks category plan 2026, page 1", "text": "Snacks promotions follow the trade promotion policy (maximum discount 25%, maximum 4 weeks)."},
    {"source": "02 Trade promotion policy, page 2", "text": "<table><tr><td>Snacks</td><td>25%</td></tr><tr><td>Beverages</td><td>20%</td></tr></table>"},
    {"source": "02 Trade promotion policy, page 1", "text": "The policy applies to all promotions."},
]})
GENIE_Q2 = mcp({"question": "net revenue Q2 FY2026", "tables": ["gold_sales"],
                "sources": ["table ai_workshop.as1056.gold_sales"], "rows": [["11562551.25"]]})
GENIE_EMPTY = mcp({"question": "competitor sales", "tables": ["gold_sales"], "rows": []})


def test_parses_the_sdk_wrapped_mcp_output():
    assert parse_tool_output(GENIE_Q2)["tables"] == ["gold_sales"]
    assert parse_tool_output("Error executing tool ask_genie: permission denied") is None


def test_document_answer_cites_the_page_holding_the_fact():
    line = sources_line("Within how many hours must stores be told about a Class I recall?",
                        "Stores must be told within 4 hours.", [RECALL])
    assert line == "Sources: 08 Returns and recall procedure, page 1"


def test_pages_without_the_answers_facts_are_not_cited():
    line = sources_line("What is the maximum discount on a Snacks promotion?",
                        "The trade promotion policy allows at most 25% on Snacks.", [DISCOUNT])
    assert "02 Trade promotion policy, page 2" in line
    assert "02 Trade promotion policy, page 1" not in line  # doesn't hold the 25%


def test_table_answer_cites_the_tables_genie_used():
    line = sources_line("What was total net revenue in Q2 FY2026?", "It was US$11,562,551.25.", [GENIE_Q2])
    assert line == "Sources: table gold_sales"


def test_combined_answer_cites_table_and_page():
    line = sources_line("Q2 breaches?", "PR-2026-022 offered 25% against a maximum of 20%.", [GENIE_Q2, DISCOUNT])
    assert line.startswith("Sources: table gold_sales; ")
    assert "02 Trade promotion policy, page 2" in line


def test_numbers_from_the_question_dont_count_as_facts():
    line = sources_line("What happened in Q2 FY2026?", "I don't have Q2 FY2026 figures.", [DISCOUNT])
    assert line == NONE_LINE


def test_decline_and_empty_genie_result_give_none():
    assert sources_line("Which competitor sells the most?", "I don't have competitor sales.", [GENIE_EMPTY]) == NONE_LINE
    assert sources_line("anything", "No tools ran.", []) == NONE_LINE


def test_at_most_two_pages_most_facts_first():
    many = mcp({"results": [
        {"source": "A, page 1", "text": "25%"},
        {"source": "B, page 1", "text": "25% 20%"},
        {"source": "C, page 1", "text": "20%"},
    ]})
    line = sources_line("q", "25% and 20%", [many])
    assert line == "Sources: B, page 1; A, page 1"


def test_number_formats_match():
    hits = mcp({"results": [{"source": "04 Distribution agreement: Northline Distribution, page 2", "text": "Tier 3: 2% rebate"}]})
    assert "04 Distribution" in sources_line("Northline rebate?", "Tier 3 at a rate of 2.0%.", [hits])


def test_model_written_sources_line_is_replaced():
    answer = "Within 4 hours.\n\nSources: Trade promotion policy, page N/A\nextra"
    assert with_sources(answer, "Sources: X") == "Within 4 hours.\n\nSources: X"
    assert with_sources("Within 4 hours.", "Sources: X") == "Within 4 hours.\n\nSources: X"
    assert with_sources("**Sources:** junk", "Sources: X") == "Sources: X"


def test_page_and_section_numbers_are_not_facts():
    """10 Dec: "policy section 3.2, page 2" made page 2 look used for a wrong 30% answer."""
    pages = mcp({"results": [{"source": "02 Trade promotion policy, page 2", "text": "3.2 Maximum duration: 4 weeks. Snacks 25%"}]})
    assert sources_line("Snacks maximum discount?", "It is 30%, see policy section 3.2, page 2 (02 Trade promotion policy).", [pages]) == NONE_LINE
    assert sources_line("Snacks maximum discount?", "It is 25% (02 Trade promotion policy, page 2).", [pages]) \
        == "Sources: 02 Trade promotion policy, page 2"


def test_facts_before_lowercase_words_still_count():
    duration = mcp({"results": [{"source": "02 Trade promotion policy, page 2", "text": "Maximum duration: 28 days (4 weeks)."}]})
    assert sources_line("Which promotions broke the policy?", "PR-2026-028 ran 42 days against 28 days.", [duration]) \
        == "Sources: 02 Trade promotion policy, page 2"


from agent_server.sources import SIX_WEEK_NOTE, finish_answer  # noqa: E402

COMPLIANCE = mcp({"question": "breaches", "tables": ["gold_promotion_compliance"],
                  "rows": [["PR-2026-022", "Maximum discount", "Breach"]]})


def test_breach_answers_get_the_six_week_note_before_sources():
    out = finish_answer("Which promotions broke the policy?", "PR-2026-022 offered 25% against 20%.\n\nSources: junk", [COMPLIANCE])
    assert out == f"PR-2026-022 offered 25% against 20%.\n\n{SIX_WEEK_NOTE}\n\nSources: table gold_promotion_compliance"


def test_no_note_when_the_answer_already_has_it_or_the_table_wasnt_used():
    said = "PR-2026-022 broke the discount rule. The 6-week rule can't be checked."
    assert SIX_WEEK_NOTE not in finish_answer("q", said, [COMPLIANCE])
    assert SIX_WEEK_NOTE not in finish_answer("q", "It was US$11,562,551.25.", [GENIE_Q2])


def test_finished_answer_starts_with_the_model_text_so_streaming_can_append():
    text = "PR-2026-022 offered 25% against 20%."
    assert finish_answer("q", text, [COMPLIANCE]).startswith(text)


def test_pages_from_a_genie_fallback_are_cited():
    fallback = mcp({"question": "nps", "sql": None, "tables": [], "rows": [],
                    "results": [{"source": "09 Consumer research summary 2026, page 2", "text": "Puffwick 18"}]})
    assert sources_line("Which brand has the lowest net promoter score?", "Puffwick, with 18.", [fallback]) \
        == "Sources: 09 Consumer research summary 2026, page 2"
