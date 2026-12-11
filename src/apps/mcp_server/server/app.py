"""MCP server app (mcp-as1056): the Larkmoor tools over MCP, for the chatbot and for Claude Code.

Based on Databricks' mcp-server-hello-world app template, using the official MCP Python SDK
(the same mcp 1.x the chatbot's client uses). The MCP endpoint is /mcp (streamable HTTP,
stateless, so any app replica can serve any request), also served at /api/mcp: the Databricks
Apps gateway accepts another app's service principal token only on /api/ routes and sends it to
the browser login (HTTP 302) elsewhere. The chatbot uses /api/mcp; Claude Code can use either.
"""
import anyio
from databricks.sdk import WorkspaceClient
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from . import larkmoor_tools as tools
from .security import SecurityMiddleware

# The SDK's DNS-rebinding check only allows localhost as the Host, which would reject every
# request through the Databricks Apps proxy. The proxy handles login, and SecurityMiddleware
# below checks Origin on /mcp, as in the Databricks template.
mcp = FastMCP(
    name="larkmoor",
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)
_client = None


def client() -> WorkspaceClient:
    """The app's own service principal; created on first use."""
    global _client
    if _client is None:
        _client = WorkspaceClient()
    return _client


# The tools are async and run their blocking SDK calls on worker threads. The MCP SDK calls a
# plain def tool directly on the event loop, so one Genie call (15-30 s) held up every other
# request: 13 questions at once (11 Dec) made the chatbot's tool calls time out after 120 s.
@mcp.tool()
async def search_documents(query: str, num_results: int = 8) -> dict:
    """Search Larkmoor Foods' ten company documents: strategy, trade promotion policy, pricing
    guidelines, the Northline distribution agreement, the Q3 FY2026 business review, the Snacks
    category plan, product specifications, returns and recall procedure, consumer research, and
    packaging commitments.

    Use it for policies, rules, targets, procedures, definitions and anything a document states.
    query: keep the question's own key words, e.g. "purchase driver most shoppers consumer
    research", not just the document's name: the query decides which pages come back.
    Each result has `source` (document title and page) to cite, the section, and the text.
    num_results: 1 to 10, default 8.
    """
    return await anyio.to_thread.run_sync(tools.search_documents, client(), query, num_results)


@mcp.tool()
async def ask_genie(question: str) -> dict:
    """Ask a question about Larkmoor's sales data, in plain English. A Genie Agent writes and runs
    SQL over the gold tables: weekly sales by store and product (net revenue, units, discounts),
    promotions and their policy checks (breaches), list prices against ceilings, volume rebates,
    allergens and product specs. Data runs from January 2025 to September 2026: for a period
    outside that, there is no data (not zero sales).

    Not for survey results (purchase drivers, brand awareness, net promoter scores, online
    shopping), policies, targets or procedures: those are in the documents (search_documents).
    If Genie can't answer from the tables, the result also holds document search results.

    Ask one specific question at a time and name the period. Returns the SQL Genie ran, the
    result rows (up to 50), and `sources`: the tables to cite.
    """
    return await anyio.to_thread.run_sync(tools.ask_genie_or_documents, client(), question)


@mcp.custom_route("/health", methods=["GET"])
@mcp.custom_route("/api/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "tools": ["search_documents", "ask_genie"]})


combined_app = mcp.streamable_http_app()
# Serve the same MCP handler at /api/mcp too (see the module docstring).
_mcp_route = next(r for r in combined_app.router.routes if getattr(r, "path", None) == "/mcp")
combined_app.router.routes.append(Route("/api/mcp", endpoint=_mcp_route.endpoint))
combined_app.add_middleware(SecurityMiddleware, origin_checked_paths={"/mcp", "/api/mcp"})
