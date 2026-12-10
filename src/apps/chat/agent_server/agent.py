import logging
import traceback
import os
from contextlib import AsyncExitStack
from typing import AsyncGenerator

import mlflow
from agents import Agent, ModelSettings, Runner, set_default_openai_api, set_default_openai_client
from agents.tracing import set_trace_processors
from databricks.sdk import WorkspaceClient
from databricks_openai import AsyncDatabricksOpenAI
from databricks_openai.agents import McpServer
from mlflow.genai.agent_server import invoke, stream
from mlflow.types.responses import (
    ResponsesAgentRequest,
    ResponsesAgentResponse,
    ResponsesAgentStreamEvent,
)

from agent_server.history import normalize_history_items
from agent_server.instructions import INSTRUCTIONS
from agent_server.sources import sources_line, with_sources
from agent_server.utils import (
    get_session_id,
    process_agent_stream_events,
)

# The model comes from the app's `llm-endpoint` serving-endpoint resource:
# databricks.yml and app.yaml set LLM_MODEL from it, so changing the endpoint
# there changes both the model and the app's permission to query it. The default
# is used when LLM_MODEL isn't set, for example in local runs.
LLM_MODEL = os.getenv("LLM_MODEL", "larkmoor-chat-model-as1056")  # gpt-4.1-nano, resources/chat_model.yml
print(f"Agent model: {LLM_MODEL} (from {'LLM_MODEL' if os.getenv('LLM_MODEL') else 'default'})", flush=True)

logger = logging.getLogger(__name__)

# NOTE: this will work for all databricks models OTHER than GPT-OSS, which uses a slightly different API
set_default_openai_client(AsyncDatabricksOpenAI())
set_default_openai_api("chat_completions")
set_trace_processors([])  # only use mlflow for trace processing
mlflow.openai.autolog()
logging.getLogger("mlflow.utils.autologging_utils").setLevel(logging.ERROR)


# The Larkmoor tools (search_documents, ask_genie) live in our own MCP server app, mcp-as1056.
# The bundle passes that app's name in LARKMOOR_MCP_APP and grants this app CAN_USE on it; we
# look its URL up at runtime. LARKMOOR_MCP_URL, if set to a full https URL, overrides the lookup
# (used for local runs). The bundle's ${resources.apps.mcp_app.url} reached the app empty.
LARKMOOR_MCP_APP = os.getenv("LARKMOOR_MCP_APP", "")
LARKMOOR_MCP_URL = os.getenv("LARKMOOR_MCP_URL", "")
_mcp_url_cache: str | None = None


def resolve_mcp_url(workspace_client: WorkspaceClient | None = None) -> str:
    """The MCP endpoint (…/api/mcp): the LARKMOOR_MCP_URL override if it is a full URL, else the
    URL of the app named in LARKMOOR_MCP_APP. Cached once found."""
    global _mcp_url_cache
    if _mcp_url_cache:
        return _mcp_url_cache
    url = LARKMOOR_MCP_URL if LARKMOOR_MCP_URL.startswith(("https://", "http://")) else ""
    if not url and LARKMOOR_MCP_APP:
        app_url = (workspace_client or WorkspaceClient()).apps.get(LARKMOOR_MCP_APP).url or ""
        if app_url and not app_url.startswith(("https://", "http://")):
            app_url = "https://" + app_url
        # /api/mcp, not /mcp: the Apps gateway accepts this app's service principal token only
        # on /api/ routes and redirects it to the browser login elsewhere (HTTP 302, 9 Dec).
        url = app_url.rstrip("/") + "/api/mcp" if app_url else ""
    if not url:
        raise RuntimeError(
            f"No MCP URL: LARKMOOR_MCP_URL={LARKMOOR_MCP_URL!r}, LARKMOOR_MCP_APP={LARKMOOR_MCP_APP!r}"
        )
    print(f"MCP server URL: {url}", flush=True)
    _mcp_url_cache = url
    return url


NO_TOOLS_REPLY = (
    "I can't reach my document search and sales data tools right now, so I can't answer. "
    "Please try again in a few minutes.\n\nSources: none (tools unavailable)"
)


async def probe_mcp_health() -> None:
    """Log what the MCP server's /health returns to this app's credentials, to tell a rejected
    token (401/403) from a network problem in the app logs."""
    import httpx

    url = "(unknown)"
    try:
        url = resolve_mcp_url().rsplit("/mcp", 1)[0] + "/health"
        headers = WorkspaceClient().config.authenticate()
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(url, headers=headers)
        print(f"MCP probe {url}: HTTP {resp.status_code} {resp.text[:200]!r}", flush=True)
    except Exception as err:
        print(f"MCP probe {url} failed: {err!r}", flush=True)


async def init_mcp_server(workspace_client: WorkspaceClient):
    # The tools run as this app's service principal (WorkspaceClient() credentials), so the
    # chatbot answers any caller who can use the app.
    return McpServer(
        url=resolve_mcp_url(workspace_client),
        name="larkmoor",
        workspace_client=workspace_client,
        timeout=120.0,  # Genie can take a minute on a cold warehouse
    )


async def larkmoor_servers() -> list[McpServer]:
    """The MCP servers to try; empty (so the agent replies NO_TOOLS_REPLY) if even the URL
    lookup fails, rather than a 500."""
    try:
        return [await init_mcp_server(WorkspaceClient())]
    except Exception as err:
        print(f"MCP server 'larkmoor' not configured: {err!r}", flush=True)
        traceback.print_exc()
        return []


async def connect_healthy_mcp_servers(
    stack: AsyncExitStack, servers: list[McpServer]
) -> tuple[list[McpServer], list[str]]:
    """Connect each MCP server and verify it can actually list its tools.

    The Agents SDK lists each server's tools lazily inside ``Runner.run``, so a server that
    connects but fails at list time (e.g. an unauthorized Genie space) would otherwise crash
    the whole request — including unrelated turns. We list tools here, per server: healthy
    servers are kept; any that fails to connect OR to list is dropped and its name returned,
    so the agent runs with whatever is available instead of erroring out.

    Returns (healthy_servers, unavailable_names).
    """
    healthy: list[McpServer] = []
    unavailable: list[str] = []
    for server in servers:
        name = getattr(server, "name", "MCP server")
        # Each server gets its own exit stack, so a failed connection is cleaned up here and
        # can't break the request's stack. BaseException is caught too: a rejected token can
        # surface as a cancellation from the MCP client's task group, which `except Exception`
        # misses and which then kills the whole request with a bare 500.
        attempt = AsyncExitStack()
        try:
            connected = await attempt.enter_async_context(server)
            await connected.list_tools()  # forces the connectivity + authorization check now
            stack.push_async_exit(attempt.pop_all())
            healthy.append(connected)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as err:  # noqa: B036
            print(f"MCP server {name!r} unavailable: {err!r}", flush=True)
            traceback.print_exc()
            await probe_mcp_health()
            try:
                await attempt.aclose()
            except BaseException as cleanup_err:  # noqa: B036
                print(f"MCP server {name!r} cleanup failed: {cleanup_err!r}", flush=True)
            unavailable.append(name)
    return healthy, unavailable


def create_agent(mcp_servers: list[McpServer] | None = None) -> Agent:
    return Agent(
        name="Larkmoor sales assistant",
        instructions=INSTRUCTIONS,
        model=LLM_MODEL,
        mcp_servers=mcp_servers or [],
        # Temperature 0: gpt-4.1-nano gave different answers to the same question run to run (10 Dec).
        model_settings=ModelSettings(temperature=0),
    )


def last_user_text(messages: list[dict]) -> str:
    """The latest user message, to keep its own numbers out of the Sources matching."""
    for item in reversed(messages):
        if item.get("role") == "user":
            content = item.get("content")
            if isinstance(content, str):
                return content
            return " ".join(p.get("text", "") for p in content or [] if isinstance(p, dict))
    return ""


def _message_text(item: dict) -> str:
    return "".join(p.get("text", "") for p in item.get("content") or [] if p.get("type") == "output_text")


def _set_message_text(item: dict, text: str) -> dict:
    """The message item with its text replaced (kept as one output_text part)."""
    parts = [p for p in item.get("content") or [] if p.get("type") != "output_text"]
    return {**item, "content": parts + [{"type": "output_text", "text": text, "annotations": []}]}


def add_sources(items: list[dict], question: str) -> list[dict]:
    """Replace the Sources line of the run's final assistant message with one built from the
    tool results (agent_server/sources.py)."""
    outputs = [i.get("output") for i in items if i.get("type") == "function_call_output"]
    for idx in range(len(items) - 1, -1, -1):
        item = items[idx]
        if item.get("type") == "message" and item.get("role") == "assistant":
            text = _message_text(item)
            line = sources_line(question, text, outputs)
            return items[:idx] + [_set_message_text(item, with_sources(text, line))] + items[idx + 1:]
    return items


def _text_item(text: str) -> dict:
    return {
        "type": "message",
        "role": "assistant",
        "id": "larkmoor-no-tools",
        "content": [{"type": "output_text", "text": text}],
    }


@invoke()
async def invoke_handler(request: ResponsesAgentRequest) -> ResponsesAgentResponse:
    if session_id := get_session_id(request):
        mlflow.update_current_trace(metadata={"mlflow.trace.session": session_id})
    async with AsyncExitStack() as stack:
        servers, _ = await connect_healthy_mcp_servers(stack, await larkmoor_servers())
        if not servers:
            return ResponsesAgentResponse(output=[_text_item(NO_TOOLS_REPLY)])
        agent = create_agent(mcp_servers=servers)
        messages = normalize_history_items([i.model_dump() for i in request.input])
        result = await Runner.run(agent, messages)
        items = [item.to_input_item() for item in result.new_items]
        return ResponsesAgentResponse(output=add_sources(items, last_user_text(messages)))


@stream()
async def stream_handler(
    request: ResponsesAgentRequest,
) -> AsyncGenerator[ResponsesAgentStreamEvent, None]:
    if session_id := get_session_id(request):
        mlflow.update_current_trace(metadata={"mlflow.trace.session": session_id})
    async with AsyncExitStack() as stack:
        servers, _ = await connect_healthy_mcp_servers(stack, await larkmoor_servers())
        if not servers:
            yield ResponsesAgentStreamEvent(type="response.output_item.done", item=_text_item(NO_TOOLS_REPLY))
            return
        agent = create_agent(mcp_servers=servers)
        messages = normalize_history_items([i.model_dump() for i in request.input])
        result = Runner.run_streamed(agent, input=messages)
        question = last_user_text(messages)
        tool_outputs: list = []
        held = None  # the latest finished assistant message, held back until we know it's the last

        async for event in process_agent_stream_events(result.stream_events()):
            data = event if isinstance(event, dict) else event.model_dump(exclude_none=True)
            item = data.get("item") or {}
            if data.get("type") == "response.output_item.done" and item.get("type") == "function_call_output":
                tool_outputs.append(item.get("output"))
            if data.get("type") == "response.output_item.done" and item.get("type") == "message" \
                    and item.get("role") == "assistant":
                if held is not None:
                    yield held
                held = data
                continue
            if held is not None:
                yield held
                held = None
            yield event

        if held is not None:
            # The final answer: stream the Sources line as one last delta, then the corrected message.
            item = held["item"]
            text = _message_text(item)
            fixed = with_sources(text, sources_line(question, text, tool_outputs))
            if fixed.startswith(text):
                yield {"type": "response.output_text.delta", "item_id": item.get("id"), "delta": fixed[len(text):]}
            yield {**held, "item": _set_message_text(item, fixed)}
