"""Tool behavior through a real MCP client connected in memory to the market server."""

from typing import Any

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from market_mcp.providers.csv_provider import CSVPriceEvidenceProvider
from market_mcp.server import create_server
from tests.fake_price_provider import FakePriceProvider

mcp = create_server(FakePriceProvider())
PRICE = "get_market_price_context"
GUARANTEED = "get_guaranteed_price_context"


async def call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    async with Client(mcp) as client:
        result = await client.call_tool(name, arguments)
    assert isinstance(result.structured_content, dict)
    return result.structured_content


async def test_strict_output_schemas() -> None:
    async with Client(mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
    price_schema = tools[PRICE].output_schema
    guaranteed_schema = tools[GUARANTEED].output_schema
    assert price_schema is not None
    assert guaranteed_schema is not None
    assert list(price_schema["properties"]) == [
        "variety",
        "week_start",
        "weeks_ago",
        "lkr_price_per_kg",
    ]
    assert list(guaranteed_schema["properties"]) == [
        "variety",
        "guaranteed_lkr_price_per_kg",
    ]
    assert price_schema["additionalProperties"] is False
    assert guaranteed_schema["additionalProperties"] is False


async def test_tools_return_canonical_price_evidence() -> None:
    price = await call(PRICE, {"variety": "Nadu"})
    guaranteed = await call(GUARANTEED, {"variety": "Samba"})
    assert price == {
        "variety": "Nadu",
        "week_start": "2026-12-07",
        "weeks_ago": 0,
        "lkr_price_per_kg": 111.0,
    }
    assert guaranteed == {
        "variety": "Samba",
        "guaranteed_lkr_price_per_kg": 130.0,
    }


async def test_earlier_week_returns_the_matching_price() -> None:
    price = await call(PRICE, {"variety": "Nadu", "weeks_ago": 2})
    assert price["week_start"] == "2026-11-23"
    assert price["lkr_price_per_kg"] == 108.0


async def test_variety_is_normalized_and_returned_as_stored() -> None:
    price = await call(PRICE, {"variety": "  nADU "})
    assert price["variety"] == "Nadu"


async def test_unknown_variety_error_lists_available_varieties() -> None:
    with pytest.raises(ToolError, match="Nadu, Samba"):
        await call(PRICE, {"variety": "Keeri"})
    with pytest.raises(ToolError, match="Nadu, Samba"):
        await call(GUARANTEED, {"variety": "Keeri"})


@pytest.mark.parametrize(
    "arguments",
    [{"weeks_ago": 1}, {"variety": ""}, {"variety": "Nadu", "weeks_ago": -1}],
    ids=["missing variety", "empty variety", "negative weeks_ago"],
)
async def test_invalid_arguments_are_rejected(arguments: dict[str, Any]) -> None:
    async with Client(mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool(PRICE, arguments)


async def test_unavailable_week_error_says_which_weeks_are_valid() -> None:
    with pytest.raises(ToolError, match="Use 0 to 2"):
        await call(PRICE, {"variety": "Nadu", "weeks_ago": 9})


async def test_missing_data_file_returns_one_unavailable_message(tmp_path: Any) -> None:
    broken = create_server(CSVPriceEvidenceProvider(tmp_path / "nope.csv"))
    async with Client(broken) as client:
        with pytest.raises(ToolError) as caught:
            await client.call_tool(PRICE, {"variety": "Nadu"})
    message = str(caught.value)
    assert "503" in message
    assert message.count("503") == 1


async def test_real_data_file_end_to_end() -> None:
    real = create_server(CSVPriceEvidenceProvider())
    async with Client(real) as client:
        latest = await client.call_tool(PRICE, {"variety": "Nadu"})
        oldest = await client.call_tool(PRICE, {"variety": "Samba", "weeks_ago": 5})
        floor = await client.call_tool(GUARANTEED, {"variety": "Nadu"})
    assert latest.structured_content is not None
    assert latest.structured_content["lkr_price_per_kg"] == 111.0
    assert oldest.structured_content is not None
    assert oldest.structured_content["week_start"] == "2026-11-02"
    assert floor.structured_content is not None
    assert floor.structured_content["guaranteed_lkr_price_per_kg"] == 120.0
