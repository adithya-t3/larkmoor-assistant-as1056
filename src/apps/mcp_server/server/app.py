"""MCP server app (mcp-as1056): the Larkmoor tools over MCP, for the chatbot and for Claude Code.

Based on Databricks' mcp-server-hello-world app template, using the official MCP Python SDK
(the same mcp 1.x the chatbot's client uses). The MCP endpoint is /mcp (streamable HTTP,
stateless, so any app replica can serve any request).
"""
from databricks.sdk import WorkspaceClient
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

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


@mcp.tool()
def search_documents(query: str, num_results: int = 5) -> dict:
    """Search Larkmoor Foods' ten company documents: strategy, trade promotion policy, pricing
    guidelines, the Northline distribution agreement, the Q3 FY2026 business review, the Snacks
    category plan, product specifications, returns and recall procedure, consumer research, and
    packaging commitments.

    Use it for policies, rules, targets, procedures, definitions and anything a document states.
    Each result has `source` (document title and page) to cite, the section, and the text.
    num_results: 1 to 10, default 5.
    """
    return tools.search_documents(client(), query, num_results)


@mcp.tool()
def ask_genie(question: str) -> dict:
    """Ask a question about Larkmoor's sales data, in plain English. A Genie Agent writes and runs
    SQL over the gold tables: weekly sales by store and product (net revenue, units, discounts),
    promotions and their policy checks (breaches), list prices against ceilings, volume rebates,
    allergens and product specs. Data runs from January 2025 to September 2026.

    Ask one specific question at a time and name the period. Returns the SQL Genie ran, the
    result rows (up to 50), and `sources`: the tables to cite.
    """
    return tools.ask_genie(client(), question)


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "tools": ["search_documents", "ask_genie"]})


combined_app = mcp.streamable_http_app()
combined_app.add_middleware(SecurityMiddleware, origin_checked_paths={"/mcp"})
