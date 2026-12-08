"""Post-deploy smoke test for the two apps, run by CI after they start (round 6, Q8).

Checks the MCP server is up, then asks the chatbot three questions through POST /responses:
one from the documents, one from the tables, and one it must decline. Every answer must end
with a Sources line. Exits non-zero if any check fails, which fails the deploy job.

Usage: python scripts/smoke_test_apps.py <schema>   (authenticates like the Databricks CLI)
The full evaluation set (the brief's 13 questions and more) is a separate milestone.
"""
import json
import sys
import time
import urllib.error
import urllib.request

CHECKS = [
    {
        "kind": "document",
        "question": "How quickly must stores and distributors be notified of a Class I recall?",
        "must_contain": ["4 hours", "08 Returns and recall procedure, page 1"],
    },
    {
        "kind": "table",
        "question": "What was Larkmoor's total net revenue in Q2 FY2026?",
        "must_contain": ["11,562,551", "gold_sales"],
    },
    {
        "kind": "decline",
        "question": "Which competitor sells the most kettle chips in the West?",
        "must_contain": ["Sources: none"],
    },
]


def answer_text(response: dict) -> str:
    """The assistant's text from a Responses API response."""
    parts = []
    for item in response.get("output", []):
        if item.get("type") == "message":
            for content in item.get("content", []):
                if content.get("type") == "output_text":
                    parts.append(content.get("text", ""))
    return "\n".join(parts)


def problems(check: dict, text: str) -> list[str]:
    """What's wrong with an answer, or an empty list if it passes."""
    found = []
    if "Sources:" not in text:
        found.append("no 'Sources:' line")
    for needle in check["must_contain"]:
        if needle not in text:
            found.append(f"missing {needle!r}")
    return found


def call(url: str, headers: dict, body: dict | None = None, timeout: int = 300) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={**headers, "Content-Type": "application/json"},
                                 method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def main(schema: str) -> int:
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()
    headers = w.config.authenticate()
    failures = 0

    mcp_url = w.apps.get(f"mcp-{schema}").url
    health = call(f"{mcp_url}/health", headers)
    print(f"MCP server {mcp_url}: {health}")
    if sorted(health.get("tools", [])) != ["ask_genie", "search_documents"]:
        print("FAIL: MCP server doesn't list both tools")
        failures += 1

    chat_url = w.apps.get(f"chat-{schema}").url
    for check in CHECKS:
        start = time.time()
        try:
            response = call(f"{chat_url}/responses", headers,
                            {"input": [{"role": "user", "content": check["question"]}]})
            text = answer_text(response)
            found = problems(check, text)
        except (urllib.error.URLError, TimeoutError) as err:
            text, found = "", [f"request failed: {err}"]
        status = "PASS" if not found else "FAIL: " + "; ".join(found)
        print(f"[{check['kind']}] {check['question']} ({time.time() - start:.0f}s) {status}")
        if found:
            failures += 1
            print("  answer:", text[:1500].replace("\n", "\n  "))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
