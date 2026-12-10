"""The answer's "Sources:" line, built from the tool results rather than written by the model.

gpt-4.1-nano wrote the line unreliably (10 Dec): wrong document, missing document numbers,
"page N/A", tool names. The tools already return exact citations, so the code picks them:

- tables: every Genie call that returned rows, as "table <name>"
- document pages: a search result counts as used when the answer repeats one of its facts,
  i.e. a number, percentage or amount that appears in the result's text but not in the question.
  At most MAX_PAGES pages, those sharing the most facts first (ties: the search's own order).
- neither: "Sources: none (not in the documents or the sales data)"

Kept free of heavy imports so the unit tests can run it without the Agents SDK.
"""
from __future__ import annotations

import json
import re

NONE_LINE = "Sources: none (not in the documents or the sales data)"
MAX_PAGES = 2

# 25%, $47,872.99, 11,681, 2.0, 4 (as in "4 hours"). Commas and trailing ".0" are normalised away.
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_SOURCES_LINE = re.compile(r"^\s*\**\s*sources?\s*\**\s*:", re.IGNORECASE)
# References, not facts: "page 2", "section 3.2", "02 Trade promotion policy", "(3.1)".
# Case-sensitive on purpose: "02 Trade" is a document number, "42 days" is a fact.
_REFERENCES = re.compile(
    r"\b[Pp]ages?\s+\d+|\b[Ss]ections?\s+[\d.]+|\b\d{2}\s+(?=[A-Z][a-z])|\(\s*\d+(?:\.\d+)+\s*\)|\b\d+\.\d+(?=\s+[A-Z])")


def _numbers(text: str) -> set[str]:
    out = set()
    for raw in _NUMBER.findall(text or ""):
        n = raw.replace(",", "").rstrip(".")
        if "." in n:
            n = n.rstrip("0").rstrip(".")
        out.add(n)
    return out


def parse_tool_output(output) -> dict | None:
    """A tool result as the Agents SDK passes it on: the MCP text content as JSON, sometimes
    wrapped as {"type": "text", "text": "<json>"} or a list of those. None if it isn't a result."""
    value = output
    for _ in range(3):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                return None
        elif isinstance(value, list) and value:
            value = value[0]
        elif isinstance(value, dict) and "text" in value and "type" in value:
            value = value["text"]
        else:
            break
    return value if isinstance(value, dict) else None


def sources_line(question: str, answer: str, tool_outputs: list) -> str:
    """The Sources line for an answer, from the raw outputs of the run's tool calls."""
    tables: list[str] = []
    pages: list[tuple[int, int, str]] = []  # (-facts shared, search order, "<doc>, page <n>")
    answer_facts = _numbers(_REFERENCES.sub(" ", answer or "")) - _numbers(question)
    order = 0
    for raw in tool_outputs:
        result = parse_tool_output(raw)
        if not result:
            continue
        if "rows" in result:  # ask_genie
            if result.get("rows"):
                for table in result.get("tables") or []:
                    if table not in tables:
                        tables.append(table)
        for hit in result.get("results") or []:  # search_documents
            order += 1
            source = hit.get("source")
            shared = answer_facts & _numbers(hit.get("text", ""))
            if source and shared:
                pages.append((-len(shared), order, source))
    cited_pages: list[str] = []
    for _, _, source in sorted(pages):
        if source not in cited_pages:
            cited_pages.append(source)
        if len(cited_pages) == MAX_PAGES:
            break
    parts = [f"table {t}" for t in tables] + cited_pages
    return "Sources: " + "; ".join(parts) if parts else NONE_LINE


def with_sources(answer: str, line: str) -> str:
    """The answer with any Sources line the model wrote removed (it and anything after it),
    and the computed line appended."""
    lines = (answer or "").rstrip().splitlines()
    for i, text in enumerate(lines):
        if _SOURCES_LINE.match(text):
            lines = lines[:i]
            break
    body = "\n".join(lines).rstrip()
    return f"{body}\n\n{line}" if body else line


SIX_WEEK_NOTE = ("The rule that promotions be requested at least 6 weeks ahead (trade promotion policy 3.4) "
                 "can't be checked: the data has no request or approval dates.")
_SIX_WEEK = re.compile(r"\b(?:6|six)[- ]weeks?\b", re.IGNORECASE)


def needs_six_week_note(answer: str, tool_outputs: list) -> bool:
    """True when the answer used the promotion compliance table and doesn't mention the 6-week
    rule. gpt-4.1-nano dropped this caveat in three runs out of three (10 Dec)."""
    if _SIX_WEEK.search(answer or ""):
        return False
    for raw in tool_outputs:
        result = parse_tool_output(raw)
        if result and result.get("rows") and "gold_promotion_compliance" in (result.get("tables") or []):
            return True
    return False


def finish_answer(question: str, answer: str, tool_outputs: list) -> str:
    """The answer as the user sees it: model text, any caveat the rules require, then the
    Sources line built from the tool results."""
    body = with_sources(answer, "").rstrip()  # drops any Sources line the model wrote
    if needs_six_week_note(body, tool_outputs):
        body = f"{body}\n\n{SIX_WEEK_NOTE}" if body else SIX_WEEK_NOTE
    return with_sources(body, sources_line(question, body, tool_outputs))
