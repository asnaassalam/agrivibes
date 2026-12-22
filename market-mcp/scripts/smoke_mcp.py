"""Protocol smoke test: start the demo server over HTTP and exercise it through a real client."""

import asyncio
import sys

from fastmcp import Client


async def main(url: str) -> None:
    async with Client(url) as client:
        print([tool.name for tool in await client.list_tools()])
        print(
            (await client.call_tool(
                "get_market_price_context",
                {"variety": "Nadu"},
            )).structured_content
        )

asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8002/mcp"))