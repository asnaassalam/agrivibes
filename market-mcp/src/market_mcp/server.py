"""Build the MCP server: one FastMCP object with the tools"""

from fastmcp import FastMCP

from market_mcp import __version__
from market_mcp.providers.base import PriceRowEvidenceProvider
from market_mcp.tools import register_market_price_tools

INSTRUCTIONS = (
    "Read-only paddy price data for Sri Lanka, from a small made-up sample file. "
    "Both tools need a variety (Nadu or Samba); if the farmer has not said which, ask "
    "before calling. Weeks are counted back from the latest week in the data, not from "
    "today's date, so always say which week a price is for. Prices are LKR per kg of paddy. "
    "Never state or estimate a price the tools did not return."
)


def create_server(
    price_provider: PriceRowEvidenceProvider,
) -> FastMCP:
    mcp = FastMCP(
        name="Market price MCP",
        instructions=INSTRUCTIONS,
        version=__version__,
        # Unexpected exceptions reach the client as a generic message, not a stack trace.
        # ToolError messages are always sent in full.
        mask_error_details=True,
    )
    register_market_price_tools(mcp, price_provider)
    return mcp
