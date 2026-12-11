"""The two Larkmoor tools: search the company documents, and ask Genie about the sales tables.

Every result carries its source, so whoever calls the tool (the chatbot, or Claude Code) can cite
it: a document and page for document chunks, the tables and SQL for Genie answers.

The functions take a WorkspaceClient-like object, so tests can pass a fake. In the app they get
WorkspaceClient(), which authenticates as the app's own service principal: the tools answer
anyone who can use the app, as the brief requires.
"""
import os
import re

INDEX_NAME = os.environ.get("LARKMOOR_INDEX", "ai_workshop.as1056.doc_chunks_index")
GENIE_SPACE_ID = os.environ.get("LARKMOOR_GENIE_SPACE_ID", "")
CATALOG_SCHEMA = INDEX_NAME.rsplit(".", 1)[0]

# What the sales tables cover. Returned with every Genie answer, so a caller can tell "no data
# for that period" from "zero sales" (11 Dec: Genie answered FY2023 revenue with US$0.00).
DATA_COVERS = "weeks of 6 January 2025 to 28 September 2026 (FY2025 Q1 to FY2026 Q3); no data outside this range"

MAX_RESULTS = 10
MAX_ROWS = 50

TABLE_RE = re.compile(r"(?:FROM|JOIN)\s+`?(?:\w+`?\.`?)?(?:\w+`?\.`?)?(\w+)`?", re.IGNORECASE)
# Names a query defines for itself (WITH ranked AS (...), totals AS (...)): not tables to cite.
CTE_RE = re.compile(r"(?:\bWITH|,)\s+`?(\w+)`?\s+AS\s*\(", re.IGNORECASE)
HTML_ROW_RE = re.compile(r"<tr>(.*?)</tr>", re.IGNORECASE | re.DOTALL)
HTML_CELL_RE = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.IGNORECASE | re.DOTALL)
HTML_TABLE_RE = re.compile(r"<table>.*?</table>", re.IGNORECASE | re.DOTALL)


def table_as_text(html: str) -> str:
    """An HTML table from ai_parse_document as plain lines, one per row, each cell named by its
    column: "Purchase driver: Taste; Share of shoppers: 71%". gpt-4.1-nano misread the raw HTML
    (10 Dec: it said the research didn't name the top purchase driver)."""
    rows = [[re.sub(r"<[^>]+>", "", c).strip() for c in HTML_CELL_RE.findall(r)]
            for r in HTML_ROW_RE.findall(html)]
    rows = [r for r in rows if any(r)]
    if len(rows) < 2:
        return " ".join(" | ".join(r) for r in rows)
    header, body = rows[0], rows[1:]
    lines = []
    for row in body:
        cells = [f"{h}: {v}" if h else v for h, v in zip(header, row)] + row[len(header):]
        lines.append("; ".join(cells))
    return "\n".join(lines)


def readable_text(chunk_text: str) -> str:
    """Chunk text with any HTML tables turned into plain lines."""
    return HTML_TABLE_RE.sub(lambda m: table_as_text(m.group(0)), chunk_text or "")


def document_source(source_document: str, source_page) -> str:
    """How a document chunk is cited, e.g. "02 Trade promotion policy, page 2"."""
    return f"{source_document}, page {int(source_page)}"


DEFAULT_RESULTS = 8  # 10 Dec: nano searched "2026 consumer research" and the answer page ranked 7th


def search_documents(client, query: str, num_results: int = DEFAULT_RESULTS) -> dict:
    """Hybrid (keyword + vector) search over the document chunks."""
    num_results = max(1, min(int(num_results), MAX_RESULTS))
    response = client.api_client.do(
        "POST",
        f"/api/2.0/vector-search/indexes/{INDEX_NAME}/query",
        body={
            "query_text": query,
            "columns": ["chunk_id", "source_document", "source_page", "section", "chunk_text"],
            "num_results": num_results,
            "query_type": "HYBRID",
        },
    )
    columns = [c["name"] for c in response["manifest"]["columns"]]
    results = []
    for row in response.get("result", {}).get("data_array", []) or []:
        r = dict(zip(columns, row))
        results.append({
            "source": document_source(r["source_document"], r["source_page"]),
            "document": r["source_document"],
            "page": int(r["source_page"]),
            "section": r["section"],
            "text": readable_text(r["chunk_text"]),
            "score": round(float(r.get("score", 0)), 4),
        })
    return {"query": query, "results": results}


def tables_in_sql(sql: str) -> list[str]:
    """Names of the tables a query reads, e.g. ["gold_sales", "gold_product_allergens"], leaving
    out the names the query defines for itself in a WITH clause."""
    own = {m.group(1).lower() for m in CTE_RE.finditer(sql or "")}
    return sorted({m.group(1) for m in TABLE_RE.finditer(sql or "") if m.group(1).lower() not in own})


def ask_genie(client, question: str) -> dict:
    """Ask the Larkmoor Genie Agent a question about the sales and policy-check tables."""
    if not GENIE_SPACE_ID:
        raise RuntimeError("LARKMOOR_GENIE_SPACE_ID is not set")
    message = client.genie.start_conversation_and_wait(GENIE_SPACE_ID, question)
    answer = {"question": question, "data_covers": DATA_COVERS, "text": None, "sql": None, "description": None,
              "tables": [], "sources": [], "columns": [], "rows": [], "row_count": 0, "truncated": False}
    for attachment in message.attachments or []:
        if attachment.text and attachment.text.content:
            answer["text"] = attachment.text.content
        if attachment.query and attachment.query.query:
            answer["sql"] = attachment.query.query
            answer["description"] = attachment.query.description
            answer["tables"] = tables_in_sql(attachment.query.query)
            result = client.genie.get_message_attachment_query_result(
                GENIE_SPACE_ID, message.conversation_id, message.id, attachment.attachment_id)
            statement = result.statement_response
            if statement and statement.manifest and statement.manifest.schema:
                answer["columns"] = [c.name for c in statement.manifest.schema.columns or []]
            rows = (statement.result.data_array if statement and statement.result else None) or []
            answer["row_count"] = len(rows)
            answer["rows"] = rows[:MAX_ROWS]
            answer["truncated"] = len(rows) > MAX_ROWS
    answer["sources"] = [f"table {CATALOG_SCHEMA}.{t}" for t in answer["tables"]]
    if answer["sql"] is None and answer["text"] is None:
        answer["text"] = "Genie returned no answer."
    return answer


def ask_genie_or_documents(client, question: str) -> dict:
    """Ask Genie; when it can't answer from the tables (no SQL), also search the documents.

    11 Dec: gpt-4.1-nano sent "which brand has the lowest net promoter score?" to Genie only, and
    declined when Genie said the tables have no survey data, although the answer is in document 09.
    Telling it to try the other tool didn't change that, so the tool does it.
    """
    answer = ask_genie(client, question)
    if answer["sql"] is None:
        answer["results"] = search_documents(client, question)["results"]
        answer["note"] = ("Genie couldn't answer from the tables. The document search results below "
                          "may answer it: use them if they do, and cite their source.")
    return answer

