"""Tests for the two apps: the MCP tools (with fake Databricks clients), the chatbot's
instructions, the apps' bundle config, and the post-deploy smoke checks. No workspace needed."""
import asyncio
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
MCP_DIR = ROOT / "src" / "apps" / "mcp_server"
CHAT_DIR = ROOT / "src" / "apps" / "chat"
sys.path[:0] = [str(MCP_DIR), str(CHAT_DIR), str(ROOT / "scripts")]

tools = importlib.import_module("server.larkmoor_tools")


# --- search_documents ----------------------------------------------------------------------

class FakeApi:
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def do(self, method, path, body=None):
        self.calls.append((method, path, body))
        cols = ["chunk_id", "source_document", "source_page", "section", "chunk_text", "score"]
        return {"manifest": {"columns": [{"name": c} for c in cols]}, "result": {"data_array": self.rows}}


def test_search_results_carry_a_citable_source():
    api = FakeApi([["c1", "08 Returns and recall procedure", 1, "3. Recall classes", "Class I: 4 hours", 0.99]])
    out = tools.search_documents(NS(api_client=api), "Class I recall", 3)
    assert out["results"][0]["source"] == "08 Returns and recall procedure, page 1"
    assert out["results"][0]["text"] == "Class I: 4 hours"
    method, path, body = api.calls[0]
    assert path == f"/api/2.0/vector-search/indexes/{tools.INDEX_NAME}/query"
    assert body["query_type"] == "HYBRID" and body["num_results"] == 3


def test_search_result_count_is_bounded():
    api = FakeApi([])
    tools.search_documents(NS(api_client=api), "q", 500)
    tools.search_documents(NS(api_client=api), "q", 0)
    assert [c[2]["num_results"] for c in api.calls] == [tools.MAX_RESULTS, 1]


# --- ask_genie -----------------------------------------------------------------------------

def fake_genie(sql, rows, text=None):
    attachment = NS(attachment_id="a1", text=NS(content=text) if text else None,
                    query=NS(query=sql, description="Net revenue") if sql else None)
    message = NS(id="m1", conversation_id="c1", attachments=[attachment])
    statement = NS(manifest=NS(schema=NS(columns=[NS(name="net_revenue_usd")])), result=NS(data_array=rows))
    return NS(genie=NS(start_conversation_and_wait=lambda space, q: message,
                       get_message_attachment_query_result=lambda *a: NS(statement_response=statement)))


def test_genie_answer_names_its_tables(monkeypatch):
    monkeypatch.setattr(tools, "GENIE_SPACE_ID", "space")
    sql = "SELECT SUM(net_revenue_usd) FROM `ai_workshop`.`as1056`.`gold_sales` WHERE fiscal_quarter = 2"
    out = tools.ask_genie(fake_genie(sql, [["11562551.25"]], "Net revenue was $11,562,551.25"), "Q2 revenue?")
    assert out["tables"] == ["gold_sales"]
    assert out["sources"] == ["table ai_workshop.as1056.gold_sales"]
    assert out["rows"] == [["11562551.25"]] and out["sql"] == sql


def test_genie_rows_are_capped(monkeypatch):
    monkeypatch.setattr(tools, "GENIE_SPACE_ID", "space")
    out = tools.ask_genie(fake_genie("SELECT * FROM gold_sales", [[i] for i in range(80)]), "all rows")
    assert out["row_count"] == 80 and len(out["rows"]) == tools.MAX_ROWS and out["truncated"]


def test_genie_needs_a_space_id(monkeypatch):
    monkeypatch.setattr(tools, "GENIE_SPACE_ID", "")
    with pytest.raises(RuntimeError):
        tools.ask_genie(fake_genie(None, []), "q")


@pytest.mark.parametrize("sql, tables", [
    ("SELECT * FROM `ai_workshop`.`as1056`.`gold_sales` s JOIN ai_workshop.as1056.gold_product_allergens a ON 1=1",
     ["gold_product_allergens", "gold_sales"]),
    ("select x from gold_rebate_quarterly", ["gold_rebate_quarterly"]),
    ("SELECT sku FROM gold_sales WHERE sku IN (SELECT sku FROM gold_product_allergens)",
     ["gold_product_allergens", "gold_sales"]),
])
def test_tables_found_in_genie_sql(sql, tables):
    assert tools.tables_in_sql(sql) == tables


def test_mcp_tools_run_concurrently(monkeypatch):
    """A slow Genie call mustn't hold up other requests (11 Dec: 13 at once timed out)."""
    import asyncio, time
    sys.path.insert(0, str(ROOT / "src" / "apps" / "mcp_server"))
    app = importlib.import_module("server.app")
    monkeypatch.setattr(app, "client", lambda: None)
    monkeypatch.setattr(app.tools, "ask_genie_or_documents", lambda c, q: time.sleep(0.5) or {"q": q})

    async def five():
        start = time.perf_counter()
        await asyncio.gather(*(app.ask_genie(f"q{i}") for i in range(5)))
        return time.perf_counter() - start
    assert asyncio.run(five()) < 1.5  # one after another would take 2.5 s


def test_search_returns_eight_results_by_default_and_asks_for_key_words():
    import inspect
    assert inspect.signature(tools.search_documents).parameters["num_results"].default == 8
    app_py = (ROOT / "src" / "apps" / "mcp_server" / "server" / "app.py").read_text()
    assert "num_results: int = 8" in app_py and "keep the question's own key words" in app_py


def test_names_a_query_defines_itself_are_not_tables():
    sql = ("WITH regional AS (SELECT region, SUM(net_revenue_usd) r FROM `ai_workshop`.`as1056`.`gold_sales` GROUP BY region), "
           "ranked AS (SELECT * FROM regional) SELECT * FROM ranked")
    assert tools.tables_in_sql(sql) == ["gold_sales"]


def test_search_results_turn_html_tables_into_plain_rows():
    html = ("09 Consumer research summary 2026, page 1, 2. What makes shoppers choose a product\n\n"
            "<table><tr><th>Purchase driver</th><th>Share of shoppers</th></tr>"
            "<tr><td>Taste</td><td>71%</td></tr><tr><td>Price</td><td>58%</td></tr></table>")
    text = tools.readable_text(html)
    assert "<" not in text
    assert "Purchase driver: Taste; Share of shoppers: 71%" in text
    assert "Purchase driver: Price; Share of shoppers: 58%" in text
    assert text.startswith("09 Consumer research summary 2026, page 1")


# --- MCP server ----------------------------------------------------------------------------

def test_mcp_server_exposes_exactly_the_two_tools():
    app = importlib.import_module("server.app")
    names = sorted(t.name for t in asyncio.run(app.mcp.list_tools()))
    assert names == ["ask_genie", "search_documents"]


def test_mcp_server_answers_on_mcp_and_api_paths():
    """The Apps gateway lets another app's service principal through only on /api/ routes."""
    from starlette.testclient import TestClient

    app = importlib.import_module("server.app")
    with TestClient(app.combined_app) as http:
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        for path in ["/mcp", "/api/mcp"]:  # one client: the session manager starts once per process
            resp = http.post(path, json=body, headers={"Accept": "application/json, text/event-stream"})
            assert resp.status_code == 200, path
            assert "search_documents" in resp.text and "ask_genie" in resp.text, path
        assert http.get("/api/health").json()["status"] == "ok"


def test_chatbot_calls_the_mcp_server_under_api():
    agent = (CHAT_DIR / "agent_server" / "agent.py").read_text()
    assert '+ "/api/mcp"' in agent


def test_mcp_server_requirements_match_the_chatbots_mcp_client():
    """databricks-openai (the chatbot's MCP client) needs mcp<2; the server is tested on the same line."""
    reqs = (MCP_DIR / "requirements.txt").read_text()
    assert "mcp>=1.24,<2" in reqs


# --- Chatbot instructions ------------------------------------------------------------------

def test_chatbot_instructions_leave_sources_to_the_code_and_include_the_answer_rules():
    instructions = importlib.import_module("agent_server.instructions").INSTRUCTIONS
    assert 'Don\'t write a "Sources:" line' in instructions
    assert "Only state facts that a tool returned" in instructions
    assert "# Answer rules" in instructions
    assert "never from memory" in instructions


def test_agent_builds_sources_in_code_at_temperature_zero():
    agent = (CHAT_DIR / "agent_server" / "agent.py").read_text()
    assert "model_settings=ModelSettings(temperature=0)" in agent
    assert "output=add_sources(items, last_user_text(messages))" in agent  # invoke
    assert "finish_answer(question, text, tool_outputs)" in agent  # stream
    assert "finish_answer(question, text, outputs)" in agent


def test_chatbot_uses_the_mcp_server_not_template_tools():
    agent = (CHAT_DIR / "agent_server" / "agent.py").read_text()
    assert 'os.getenv("LARKMOOR_MCP_APP"' in agent
    assert "url=resolve_mcp_url(workspace_client)" in agent
    assert "INSTRUCTIONS" in agent
    assert "get_current_time" not in agent and "system/ai" not in agent


# --- Bundle config for the apps ------------------------------------------------------------

def apps() -> dict:
    return yaml.safe_load((ROOT / "resources" / "apps.yml").read_text())["resources"]["apps"]


def test_app_names_follow_the_brief():
    assert apps()["chat_app"]["name"] == "chat-${var.schema}"
    assert apps()["mcp_app"]["name"] == "mcp-${var.schema}"


def test_reviewers_can_use_both_apps():
    for app in apps().values():
        assert {"group_name": "${var.reviewers_group}", "level": "CAN_USE"} in app["permissions"]


def test_chatbot_reaches_the_mcp_server_and_the_model():
    chat = apps()["chat_app"]
    env = {e["name"]: e for e in chat["config"]["env"]}
    assert env["LARKMOOR_MCP_APP"]["value"] == "${resources.apps.mcp_app.name}"
    assert "LARKMOOR_MCP_URL" not in env
    assert env["LLM_MODEL"]["value_from"] == "llm-endpoint"
    res = {r["name"]: r for r in chat["resources"]}
    assert res["mcp-server"]["app"] == {"name": "${resources.apps.mcp_app.name}", "permission": "CAN_USE"}
    # The MCP app's own permission list must name the chatbot too: it replaces the app's whole
    # list on deploy, which dropped the grant from the chatbot's app resource (9 Dec, HTTP 401).
    assert {"service_principal_name": "${resources.apps.chat_app.service_principal_client_id}",
            "level": "CAN_USE"} in apps()["mcp_app"]["permissions"]
    assert res["llm-endpoint"]["serving_endpoint"]["permission"] == "CAN_QUERY"


def test_mcp_server_holds_the_data_access():
    mcp = apps()["mcp_app"]
    res = {r["name"]: r for r in mcp["resources"]}
    assert res["genie-space"]["genie_space"]["permission"] == "CAN_RUN"
    assert res["sql-warehouse"]["sql_warehouse"]["permission"] == "CAN_USE"
    schema = yaml.safe_load((ROOT / "resources" / "schema.yml").read_text())["resources"]["schemas"]["larkmoor_schema"]
    assert {"principal": "${resources.apps.mcp_app.service_principal_client_id}",
            "privileges": ["USE_SCHEMA", "SELECT"]} in schema["grants"]


def test_ci_starts_mcp_before_chat_then_smoke_tests():
    script = "\n".join(yaml.safe_load((ROOT / ".gitlab-ci.yml").read_text())["bundle_deploy"]["script"])
    assert script.index("bundle run mcp_app") < script.index("bundle run chat_app") < script.index("smoke_test_apps.py")


# --- Smoke checks --------------------------------------------------------------------------

smoke = importlib.import_module("smoke_test_apps")


def test_smoke_check_needs_sources_and_expected_facts():
    check = smoke.CHECKS[0]
    good = "Within 4 hours.\n\nSources: 08 Returns and recall procedure, page 1"
    assert smoke.problems(check, good) == []
    assert "no 'Sources:' line" in smoke.problems(check, "Within 4 hours, see document 08 page 1")


def test_smoke_reads_text_from_a_responses_api_reply():
    reply = {"output": [{"type": "function_call", "name": "search_documents"},
                        {"type": "message", "content": [{"type": "output_text", "text": "Hi"}]}]}
    assert smoke.answer_text(reply) == "Hi"


def test_chatbot_survives_any_mcp_connection_failure():
    """A rejected token can surface as a cancellation (BaseException); the chatbot must still reply."""
    agent = (CHAT_DIR / "agent_server" / "agent.py").read_text()
    assert "except BaseException as err:" in agent
    assert "stack.push_async_exit(attempt.pop_all())" in agent
    assert "NO_TOOLS_REPLY" in agent and "probe_mcp_health" in agent


def test_chatbot_dependencies_are_locked():
    lock = (CHAT_DIR / "uv.lock").read_text()
    assert 'name = "databricks-openai"' in lock and 'name = "mcp"' in lock


# --- Claude Code ---------------------------------------------------------------------------------

def test_claude_code_config_reaches_the_mcp_app_without_a_stored_token():
    import json

    server = json.loads((ROOT / ".mcp.json").read_text())["mcpServers"]["larkmoor"]
    assert server["type"] == "http"
    assert server["url"].startswith("https://mcp-as1056-") and server["url"].endswith("/mcp")
    assert server["headersHelper"] == "sh scripts/mcp_headers.sh"
    assert "headers" not in server  # the token comes from the helper at connection time
    helper = (ROOT / "scripts" / "mcp_headers.sh").read_text()
    assert "databricks auth token" in helper and '"Authorization": "Bearer "' in helper


# --- The chatbot's model (gpt-4.1-nano via a Databricks external model endpoint) ------------------

def chat_model_endpoint() -> dict:
    return yaml.safe_load((ROOT / "resources" / "chat_model.yml").read_text())["resources"]["model_serving_endpoints"]["chat_model"]


def test_chatbot_runs_on_the_foundry_nano_endpoint():
    res = {r["name"]: r for r in apps()["chat_app"]["resources"]}
    assert res["llm-endpoint"]["serving_endpoint"] == {
        "name": "${resources.model_serving_endpoints.chat_model.name}", "permission": "CAN_QUERY"}
    entity = chat_model_endpoint()["config"]["served_entities"][0]["external_model"]
    assert entity["provider"] == "openai" and entity["task"] == "llm/v1/chat"
    cfg = entity["openai_config"]
    assert cfg["openai_api_type"] == "openai"  # Foundry's OpenAI-compatible v1 endpoint
    assert cfg["openai_api_base"] == "${var.foundry_api_base}"
    assert entity["name"] == "${var.foundry_deployment}"


def test_foundry_key_comes_from_a_databricks_secret():
    cfg = chat_model_endpoint()["config"]["served_entities"][0]["external_model"]["openai_config"]
    assert cfg["openai_api_key"] == "{{secrets/larkmoor-${var.schema}/foundry-key}}"
    assert "openai_api_key_plaintext" not in cfg


def test_chatbot_keeps_query_access_to_its_model():
    """A bundle permission list replaces the endpoint's whole list, so it must name the chatbot."""
    assert {"service_principal_name": "${resources.apps.chat_app.service_principal_client_id}",
            "level": "CAN_QUERY"} in chat_model_endpoint()["permissions"]


def test_foundry_details_are_filled_in():
    """Guard: CI must not deploy the endpoint with placeholder values."""
    variables = yaml.safe_load((ROOT / "databricks.yml").read_text())["variables"]
    assert variables["foundry_api_base"]["default"].startswith("https://")
    assert variables["foundry_api_base"]["default"].endswith("/openai/v1")
    assert variables["foundry_deployment"]["default"] == "gpt-4.1-nano"


def test_answer_rules_keep_the_six_week_caveat():
    rules = (CHAT_DIR / "agent_server" / "answer_rules.md").read_text()
    assert '"Trade promotion policy, page 2"' not in rules  # old example without the document number
    assert "Every answer about promotion breaches must say this" in rules


def test_genie_answers_say_what_period_the_data_covers(monkeypatch):
    """11 Dec: Genie answered FY2023 revenue with US$0.00 (COALESCE of no rows)."""
    monkeypatch.setattr(tools, "GENIE_SPACE_ID", "space")
    assert "6 January 2025 to 28 September 2026" in tools.DATA_COVERS
    out = tools.ask_genie(fake_genie("SELECT 0 FROM gold_sales", [["0.00"]]), "FY2023 revenue?")
    assert out["data_covers"] == tools.DATA_COVERS
    space = (ROOT / "src" / "genie" / "build_space.py").read_text()
    assert "never COALESCE an empty result to 0" in space
    rules = (CHAT_DIR / "agent_server" / "answer_rules.md").read_text()
    assert "means there is no data, not zero sales" in rules


def test_survey_questions_go_to_the_documents():
    """11 Dec: the net promoter score question went to Genie only, and was declined."""
    app_py = (ROOT / "src" / "apps" / "mcp_server" / "server" / "app.py").read_text()
    assert "net promoter scores" in app_py and "those are in the documents (search_documents)" in app_py
    rules = (CHAT_DIR / "agent_server" / "answer_rules.md").read_text()
    assert "try the other tool" in rules


def test_genie_without_sql_falls_back_to_document_search(monkeypatch):
    """11 Dec: the net promoter score question went to Genie only and was declined."""
    monkeypatch.setattr(tools, "GENIE_SPACE_ID", "space")
    searched = []
    monkeypatch.setattr(tools, "search_documents", lambda c, q: searched.append(q) or {
        "query": q, "results": [{"source": "09 Consumer research summary 2026, page 2", "text": "Puffwick 18"}]})
    out = tools.ask_genie_or_documents(fake_genie(None, [], "No survey data in these tables."), "Lowest NPS?")
    assert searched == ["Lowest NPS?"]
    assert out["results"][0]["source"] == "09 Consumer research summary 2026, page 2" and "note" in out
    searched.clear()
    out = tools.ask_genie_or_documents(fake_genie("SELECT 1 FROM gold_sales", [["1"]]), "Q2 revenue?")
    assert searched == [] and "results" not in out
