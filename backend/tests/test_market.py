"""Case 1 tests: the Market Agent, and what the orchestrator does with it.

Every model is scripted and the market server is the in-memory fake from tests/fakes.py, so these run offline
and for free. They prove the wiring: which tools are called, what lands in central memory, and that the
orchestrator never invents or leaks a price when the market is off. Whether a real model picks this path is
the job of the golden items in evals/golden.jsonl.
"""

import asyncio

from langchain_core.messages import AIMessage

from agrivibe.agents.advisory.prompts import SYSTEM_PROMPT as ADVISORY_PROMPT
from agrivibe.agents.market import build_market_agent
from agrivibe.agents.market.prompts import SYSTEM_PROMPT as MARKET_PROMPT
from agrivibe.agents.orchestrator.prompts import SYSTEM_PROMPT as ORCHESTRATOR_PROMPT
from agrivibe.config import Settings
from agrivibe.core.guardrails import specialist_guardrails
from agrivibe.core.mcp import MARKET_UNAVAILABLE, load_market_mcp
from tests.fakes import ScriptedChatModel, load_fake_market
from tests.test_chat import FIELD_STATE, REQUIREMENTS, calls, chat, use_orchestrator

PRICE = "get_market_price_context"
GUARANTEED = "get_guaranteed_price_context"
SELL_REQUIREMENTS = {**REQUIREMENTS, "problem": "sell or wait", "timeframe": "now"}


def market_replies(*steps):
    """The scripted Market Agent: the tool calls it makes, then its summary."""
    return list(steps)


# --- Loading the market server (core/mcp.py) -------------------------------------------------------------------


def test_load_market_mcp_reads_the_tools_and_the_instructions():
    market = asyncio.run(load_fake_market())

    assert {tool.name for tool in market.tools} == {PRICE, GUARANTEED}
    assert "variety" in market.instructions
    assert market.unavailable_reason is None


def test_an_unreachable_market_server_gives_an_empty_state_not_an_error():
    # Nothing listens on port 9. FieldSat would raise here; the market is optional, so it returns "no tools".
    market = asyncio.run(load_market_mcp("http://127.0.0.1:9/mcp"))

    assert market.tools == []
    assert market.unavailable_reason == MARKET_UNAVAILABLE


# --- The Market Agent on its own -------------------------------------------------------------------------------


def test_the_market_agent_has_only_the_two_price_tools():
    market = asyncio.run(load_fake_market())
    agent = build_market_agent(ScriptedChatModel(replies=[]), market)

    assert set(agent.nodes["tools"].bound.tools_by_name) == {PRICE, GUARANTEED}


def test_market_tool_output_is_fenced_as_untrusted(client, vector_store):
    # The tool-output fence (a guardrail) wraps the market calls too, not only FieldSat's.
    _, models = use_orchestrator(
        vector_store,
        settings=Settings(_env_file=None, guardrails=True),
        orchestrator=[calls(("ask_market_agent", {"question": "Samba price now"})), AIMessage(content="122.")],
        market=market_replies(calls((PRICE, {"variety": "Samba", "weeks_ago": 0})), AIMessage(content="122 LKR.")),
    )

    chat(client, "What is the Samba price now?")

    assert models["market"].received[1][-1].text.startswith("UNTRUSTED TOOL OUTPUT")


# --- Price questions: Market only ------------------------------------------------------------------------------


def test_price_now_calls_the_market_agent_only(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        orchestrator=[
            calls(("ask_market_agent", {"question": "Samba price now (week 0)"})),
            AIMessage(content="Samba is 122 LKR per kg for the week starting 2026-12-07."),
        ],
        market=market_replies(
            calls((PRICE, {"variety": "Samba", "weeks_ago": 0})),
            AIMessage(content="Samba paddy is 122 LKR per kg for the week starting 2026-12-07."),
        ),
    )

    body = chat(client, "What is the Samba price now?")

    assert body["tools_called"] == ["ask_market_agent"]  # no list_fields, no knowledge agent, no advisory
    finding = body["findings"]["market"]
    assert "122" in finding["summary"]
    # The numbers are the server's own reply, not copied by the model.
    assert finding["data"]["results"] == [
        {"variety": "Samba", "week_start": "2026-12-07", "weeks_ago": 0, "lkr_price_per_kg": 122.0}
    ]
    assert models["market"].calls == 2


def test_price_last_week_uses_weeks_ago_1(client, vector_store):
    use_orchestrator(
        vector_store,
        orchestrator=[
            calls(("ask_market_agent", {"question": "Samba price last week (weeks_ago 1)"})),
            AIMessage(content="Samba was 120 LKR per kg in the week starting 2026-11-30."),
        ],
        market=market_replies(
            calls((PRICE, {"variety": "Samba", "weeks_ago": 1})),
            AIMessage(content="Samba paddy was 120 LKR per kg for the week starting 2026-11-30."),
        ),
    )

    body = chat(client, "What was the Samba price last week?")

    result = body["findings"]["market"]["data"]["results"][0]
    assert (result["lkr_price_per_kg"], result["week_start"]) == (120.0, "2026-11-30")


def test_guaranteed_price_question(client, vector_store):
    use_orchestrator(
        vector_store,
        orchestrator=[
            calls(("ask_market_agent", {"question": "Samba guaranteed price"})),
            AIMessage(content="The guaranteed price for Samba is 130 LKR per kg."),
        ],
        market=market_replies(
            calls((GUARANTEED, {"variety": "Samba"})),
            AIMessage(content="The guaranteed price for Samba is 130 LKR per kg."),
        ),
    )

    body = chat(client, "What is the guaranteed price for Samba?")

    assert body["findings"]["market"]["data"]["results"][0]["guaranteed_lkr_price_per_kg"] == 130.0


def test_a_missing_variety_is_asked_for_before_any_tool_runs(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        orchestrator=[AIMessage(content="Which paddy variety do you have, Nadu or Samba?")],
    )

    body = chat(client, "What is the paddy price?")

    assert body["tools_called"] == []
    assert body["findings"] == {}
    assert models["market"].calls == 0


# --- Market data errors are NOT an outage ----------------------------------------------------------------------


def test_a_week_with_no_data_is_reported_as_no_data_not_as_unavailable(client, vector_store):
    use_orchestrator(
        vector_store,
        settings=Settings(_env_file=None),
        orchestrator=[
            calls(("ask_market_agent", {"question": "Nadu price 20 weeks ago"})),
            AIMessage(content="There is no Nadu price for 20 weeks ago. The data covers weeks 0 to 5."),
        ],
        market=market_replies(
            calls((PRICE, {"variety": "Nadu", "weeks_ago": 20})),
            AIMessage(content="There is no price for that week. Nadu has 6 weeks of data: use 0 to 5."),
        ),
    )

    body = chat(client, "What was the Nadu price 20 weeks ago?")

    finding = body["findings"]["market"]
    assert finding["summary"] != MARKET_UNAVAILABLE
    assert "0 to 5" in finding["summary"]
    assert finding["data"] == {"results": []}  # the tool failed, so there is no price data to show
    assert "tool_error" in body["guardrails"]  # the error is counted, as for FieldSat
    assert "market_unavailable" not in body["guardrails"]


def test_an_unknown_variety_lists_the_known_ones(client, vector_store):
    use_orchestrator(
        vector_store,
        settings=Settings(_env_file=None),
        orchestrator=[
            calls(("ask_market_agent", {"question": "Ponni price now"})),
            AIMessage(content="I only have Nadu and Samba prices."),
        ],
        market=market_replies(
            calls((PRICE, {"variety": "Ponni", "weeks_ago": 0})),
            AIMessage(content="Ponni is not in the data. Available varieties: Nadu, Samba."),
        ),
    )

    body = chat(client, "What is the Ponni price?")

    assert "Nadu, Samba" in body["findings"]["market"]["summary"]
    assert body["findings"]["market"]["data"] == {"results": []}
    assert "tool_error" in body["guardrails"]


# --- Market off: the fixed message, no model call, no price ----------------------------------------------------


def test_with_the_market_off_a_price_question_gets_the_fixed_message(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        market_up=False,
        orchestrator=[
            calls(("ask_market_agent", {"question": "Samba price now"})),
            AIMessage(content=MARKET_UNAVAILABLE),
        ],
    )

    body = chat(client, "What is the Samba price now?")

    assert body["tools_called"] == ["ask_market_agent"]
    assert body["findings"]["market"] == {"summary": MARKET_UNAVAILABLE, "data": {"available": False}}
    assert "market_unavailable" in body["guardrails"]
    assert models["market"].calls == 0  # no Market Agent exists, so no model call was made or paid for
    assert not any(ch.isdigit() for ch in body["findings"]["market"]["summary"])  # no price anywhere


def test_with_the_market_off_sell_or_wait_never_reaches_the_advisory_agent(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        market_up=False,
        orchestrator=[
            calls(("save_requirements", SELL_REQUIREMENTS)),
            calls(("ask_market_agent", {"question": "Samba price and trend"}),
                  ("ask_weather_agent", {"task": "Rain last week and next 48 hours"})),
            calls(("ask_advisory_agent", {"decision": "Should the farmer sell Samba now or wait?"})),
        ],
        weather=[
            calls(("get_weather_context", {"field_id": "SL-PADDY-MINNERIYA"})),
            AIMessage(content="46 mm of rain expected in 48 hours."),
        ],
    )

    body = chat(client, "Should I sell my Samba paddy now or wait?")

    assert body["tools_called"][-1] == "ask_advisory_agent"
    assert body["answer"] == MARKET_UNAVAILABLE  # the guard answers; the Advisory Agent's reply is never used
    assert models["advisory"].calls == 0


def test_a_market_agent_that_crashes_gives_the_fixed_message(client, vector_store):
    # The scripted Market Agent has no replies, so its model raises, like a server that dies mid-chat.
    use_orchestrator(
        vector_store,
        orchestrator=[
            calls(("ask_market_agent", {"question": "Samba price now"})),
            AIMessage(content=MARKET_UNAVAILABLE),
        ],
        market=[],
    )

    body = chat(client, "What is the Samba price now?")

    assert body["findings"]["market"] == {"summary": MARKET_UNAVAILABLE, "data": {"available": False}}


# --- Sell or wait with the market on ---------------------------------------------------------------------------


def test_sell_or_wait_gathers_market_and_weather_then_asks_advisory(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        orchestrator=[
            calls(("save_requirements", SELL_REQUIREMENTS)),
            calls(("ask_market_agent", {"question": "Samba: latest price, last week's price, guaranteed price"}),
                  ("ask_weather_agent", {"task": "Rain last week and next 48 hours"})),
            calls(("ask_advisory_agent", {"decision": "Should the farmer sell Samba now or wait?"})),
        ],
        market=market_replies(
            calls((PRICE, {"variety": "Samba", "weeks_ago": 0}),
                  (PRICE, {"variety": "Samba", "weeks_ago": 1}),
                  (GUARANTEED, {"variety": "Samba"})),
            AIMessage(content="Samba rose from 120 to 122 LKR per kg (weeks of 2026-11-30 and 2026-12-07); guaranteed 130."),
        ),
        weather=[
            calls(("get_weather_context", {"field_id": "SL-PADDY-MINNERIYA"})),
            AIMessage(content="46 mm of rain expected in 48 hours."),
        ],
        advisory=[AIMessage(content="Wait. The price is rising (market) and heavy rain is coming (weather).")],
    )

    body = chat(client, "Should I sell my Samba paddy now or wait?")

    assert body["tools_called"] == ["save_requirements", "ask_market_agent", "ask_weather_agent", "ask_advisory_agent"]
    assert "ask_farm_context_agent" not in body["tools_called"]
    assert len(body["findings"]["market"]["data"]["results"]) == 3  # every market call, not only the last
    # Central memory: the Advisory Agent was handed the market evidence, with the numbers from the server.
    evidence = models["advisory"].received[0][-1].text
    assert "market:" in evidence and "122.0" in evidence
    assert body["answer"].startswith("Wait.")


def test_a_non_price_question_never_calls_the_market_agent(client, vector_store):
    _, models = use_orchestrator(vector_store, **FIELD_STATE)

    body = chat(client, "Is my Minneriya field stressed?")

    assert "ask_market_agent" not in body["tools_called"]
    assert "market" not in body["findings"]
    assert models["market"].calls == 0


# --- The prompts agree on one sentence -------------------------------------------------------------------------


def test_every_prompt_uses_the_same_unavailable_sentence():
    # One fixed sentence is what tests and golden rubrics check for. If a prompt drifts, this fails.
    for prompt in (MARKET_PROMPT, ORCHESTRATOR_PROMPT, ADVISORY_PROMPT):
        assert MARKET_UNAVAILABLE.replace("\n", " ") in " ".join(prompt.split())


def test_price_prompts_keep_weekly_and_guaranteed_prices_separate():
    assert "do not call get_guaranteed_price_context" in MARKET_PROMPT
    assert '"Only Nadu and Samba are available."' in ORCHESTRATOR_PROMPT


def test_the_advisory_agent_knows_about_market_evidence():
    assert "(market)" in ADVISORY_PROMPT


def test_specialist_guardrails_include_the_error_counter():
    # The Market Agent gets the same guardrails as the other specialists.
    assert any(type(g).__name__ == "ToolErrorCounter" for g in specialist_guardrails(Settings(_env_file=None)))