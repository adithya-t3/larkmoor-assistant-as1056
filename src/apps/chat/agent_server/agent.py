import logging
import os
from contextlib import AsyncExitStack
from typing import AsyncGenerator

import mlflow
from agents import Agent, Runner, set_default_openai_api, set_default_openai_client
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
from agent_server.utils import (
    get_session_id,
    process_agent_stream_events,
)

# The model comes from the app's `llm-endpoint` serving-endpoint resource:
# databricks.yml and app.yaml set LLM_MODEL from it, so changing the endpoint
# there changes both the model and the app's permission to query it. The default
# is used when LLM_MODEL isn't set, for example in local runs.
LLM_MODEL = os.getenv("LLM_MODEL", "databricks-claude-sonnet-5-5")
print(f"Agent model: {LLM_MODEL} (from {'LLM_MODEL' if os.getenv('LLM_MODEL') else 'default'})", flush=True)

logger = logging.getLogger(__name__)

# NOTE: this will work for all databricks models OTHER than GPT-OSS, which uses a slightly different API
set_default_openai_client(AsyncDatabricksOpenAI())
set_default_openai_api("chat_completions")
set_trace_processors([])  # only use mlflow for trace processing
mlflow.openai.autolog()
logging.getLogger("mlflow.utils.autologging_utils").setLevel(logging.ERROR)


# The Larkmoor tools (search_documents, ask_genie) live in our own MCP server app, mcp-as1056.
# The bundle sets LARKMOOR_MCP_URL from that app's URL and grants this app CAN_USE on it.
LARKMOOR_MCP_URL = os.getenv("LARKMOOR_MCP_URL", "")

NO_TOOLS_REPLY = (
    "I can't reach my document search and sales data tools right now, so I can't answer. "
    "Please try again in a few minutes.\n\nSources: none (tools unavailable)"
)


async def init_mcp_server(workspace_client: WorkspaceClient):
    # The tools run as this app's service principal (WorkspaceClient() credentials), so the
    # chatbot answers any caller who can use the app.
    return McpServer(
        url=LARKMOOR_MCP_URL,
        name="larkmoor",
        workspace_client=workspace_client,
        timeout=120.0,  # Genie can take a minute on a cold warehouse
    )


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
        try:
            connected = await stack.enter_async_context(server)
            await connected.list_tools()  # forces the connectivity + authorization check now
            healthy.append(connected)
        except Exception:
            logger.warning("MCP server %r unavailable; continuing without it.", name, exc_info=True)
            unavailable.append(name)
    return healthy, unavailable


def create_agent(mcp_servers: list[McpServer] | None = None) -> Agent:
    return Agent(
        name="Larkmoor sales assistant",
        instructions=INSTRUCTIONS,
        model=LLM_MODEL,
        mcp_servers=mcp_servers or [],
    )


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
        servers, _ = await connect_healthy_mcp_servers(stack, [await init_mcp_server(WorkspaceClient())])
        if not servers:
            return ResponsesAgentResponse(output=[_text_item(NO_TOOLS_REPLY)])
        agent = create_agent(mcp_servers=servers)
        messages = normalize_history_items([i.model_dump() for i in request.input])
        result = await Runner.run(agent, messages)
        return ResponsesAgentResponse(output=[item.to_input_item() for item in result.new_items])


@stream()
async def stream_handler(
    request: ResponsesAgentRequest,
) -> AsyncGenerator[ResponsesAgentStreamEvent, None]:
    if session_id := get_session_id(request):
        mlflow.update_current_trace(metadata={"mlflow.trace.session": session_id})
    async with AsyncExitStack() as stack:
        servers, _ = await connect_healthy_mcp_servers(stack, [await init_mcp_server(WorkspaceClient())])
        if not servers:
            yield ResponsesAgentStreamEvent(type="response.output_item.done", item=_text_item(NO_TOOLS_REPLY))
            return
        agent = create_agent(mcp_servers=servers)
        messages = normalize_history_items([i.model_dump() for i in request.input])
        result = Runner.run_streamed(agent, input=messages)

        async for event in process_agent_stream_events(result.stream_events()):
            yield event
