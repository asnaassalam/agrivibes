from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel

from agrivibe.agents.market.prompts import SYSTEM_PROMPT
from agrivibe.core.mcp import MarketMCP, pick_tools


def build_market_agent(model: BaseChatModel, market: MarketMCP, guardrails=()):
    """Builds the Market Agent: paddy prices and the guaranteed price, from the market server.

    Build it only when the market server was reached (market.tools is not empty). If it was not,
    pass None to the orchestrator instead.

    Args:
        model: The chat model that reads the prices and writes the summary.
        market: The market server's tools and instructions. This agent keeps
            get_market_price_context and get_guaranteed_price_context, and its prompt ends with
            the server's instructions.
        guardrails: Middleware around the market calls, such as the tool-output fence and the
            error counter.

    Returns:
        A compiled agent graph. Run it with `ainvoke`, because MCP tools are async. It needs no
        field context, because price tools take a variety and not a field. The last message holds
        the summary, and each tool's reply is in a ToolMessage's artifact, under "structured_content".

    Raises:
        KeyError: If the server does not offer one of the two tools.
    """
    
    return create_agent(
        model,
        tools=pick_tools(market.tools, "get_market_price_context", "get_guaranteed_price_context"),
        system_prompt=market.prompt(SYSTEM_PROMPT),
        middleware=list(guardrails),  
        name="market_agent",
    )
        
      