"""The names, schemas, and instructions the server advertises."""

from fastmcp import Client

from market_mcp.server import create_server
from tests.fake_price_provider import FakePriceProvider

mcp = create_server(FakePriceProvider())


async def test_server_advertises_two_read_only_tools() -> None:
    async with Client(mcp) as client:
        tools = await client.list_tools()
    assert [tool.name for tool in tools] == [
        "get_market_price_context",
        "get_guaranteed_price_context",
    ]
    for tool in tools:
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.open_world_hint is False


async def test_input_schemas_carry_descriptions_and_validation_rules() -> None:
    async with Client(mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
    price = tools["get_market_price_context"]
    guaranteed = tools["get_guaranteed_price_context"]

    assert "LKR per kg" in (price.description or "")
    assert price.input_schema["required"] == ["variety"]
    assert price.input_schema["properties"]["variety"]["minLength"] == 1
    assert price.input_schema["properties"]["variety"]["description"]
    assert price.input_schema["properties"]["weeks_ago"]["minimum"] == 0
    assert price.input_schema["properties"]["weeks_ago"]["description"]
    assert guaranteed.input_schema["properties"]["variety"]["description"]
    assert guaranteed.input_schema["required"] == ["variety"]
    description = " ".join((guaranteed.description or "").split())
    assert "only when the farmer explicitly asks" in description
    assert "Do not call it for a question only about the weekly market price" in description


async def test_server_instructions_say_never_to_invent_a_price() -> None:
    async with Client(mcp) as client:
        instructions = client.instructions or ""
    assert "Never state or estimate a price" in instructions
