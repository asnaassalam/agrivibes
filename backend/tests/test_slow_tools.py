"""Case 2 tests: slow and broken tools.

Every model is scripted and FieldSat and the market server are the in-memory fakes from tests/fakes.py, so these
run offline and for free. They prove the mechanics: the time limit, the `missing` list, and the cache. Whether a
real model words the "this information is unavailable" sentence well is the job of the golden items.
"""

import asyncio
import time

import pytest
from langchain.messages import ToolMessage
from langchain_core.messages import AIMessage
from langchain_core.tools import StructuredTool
from pydantic import ValidationError

from agrivibe.agents.orchestrator.tools import failed_tools
from agrivibe.config import Settings
from agrivibe.core.cache import ToolCache, cached
from agrivibe.core.guardrails import start_recording
from agrivibe.service.chatting import missing_specialists
from tests.test_chat import FIELD_STATE, MINNERIYA, REQUIREMENTS, calls, chat, use_orchestrator

SLOW = "SL-PADDY-SLOW"
SAT_FAIL = "SL-PADDY-SAT-FAIL"
KEYS = {"openai_api_key": "test-key", "pinecone_api_key": "test-key", "_env_file": None}


def field_state_replies(field_id, satellite_reply, weather_reply):
    """The scripted turn for 'how is my field?' on `field_id`: save the field, ask two specialists, answer."""
    return {
        "orchestrator": [
            calls(("save_requirements", {**REQUIREMENTS, "field_id": field_id})),
            calls(("ask_farm_context_agent", {"task": "NDVI trend over 14 days"}),
                  ("ask_weather_agent", {"task": "Rain last week and next 48 hours"})),
            AIMessage(content="Here is what I could find about your field."),
        ],
        "farm_context": [
            calls(("get_satellite_analysis", {"field_id": field_id, "comparison_days": 14})),
            AIMessage(content=satellite_reply),
        ],
        "weather": [
            calls(("get_weather_context", {"field_id": field_id})),
            AIMessage(content=weather_reply),
        ],
    }


# --- Settings: defaults, env names and clear errors ------------------------------------------------------------


def test_the_new_settings_have_defaults():
    settings = Settings(**KEYS)

    assert settings.specialist_timeout_s == 30.0
    assert settings.tool_cache_ttl_s == 300.0


def test_the_new_settings_are_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("SPECIALIST_TIMEOUT_S", "8")
    monkeypatch.setenv("TOOL_CACHE_TTL_S", "60")

    settings = Settings(**KEYS)

    assert settings.specialist_timeout_s == 8.0
    assert settings.tool_cache_ttl_s == 60.0


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("specialist_timeout_s", 0),
        ("specialist_timeout_s", -5),
        ("specialist_timeout_s", "soon"),
        ("tool_cache_ttl_s", -1),
        ("tool_cache_ttl_s", "forever"),
    ],
)
def test_an_invalid_setting_stops_the_app_with_a_clear_error(name, value):
    with pytest.raises(ValidationError, match=name):
        Settings(**KEYS, **{name: value})


# --- The time limit --------------------------------------------------------------------------------------------


def test_a_slow_specialist_is_cut_off_and_the_others_still_answer(client, vector_store):
    use_orchestrator(
        vector_store, timeout_s=0.5,
        **field_state_replies(SLOW, "NDVI fell 15.2% in 14 days.", "46 mm of rain expected in 48 hours."),
    )

    started = time.monotonic()
    body = chat(client, "How is my field SL-PADDY-SLOW?")
    seconds = time.monotonic() - started

    assert seconds < 3  # the fake satellite tool takes 5 s: the turn did not wait for it
    assert body["missing"] == ["farm_context"]
    assert body["findings"]["farm_context"]["data"] == {}
    assert "not available right now" in body["findings"]["farm_context"]["summary"]
    assert body["findings"]["weather"]["data"]["rainfall_last_7_days_mm"] == 112.0  # weather carried on
    assert "specialist_timeout" in body["guardrails"]


def test_with_time_to_spare_nothing_is_missing(client, vector_store):
    use_orchestrator(vector_store, timeout_s=30, **FIELD_STATE)

    body = chat(client, "Is my Minneriya field stressed?")

    assert body["missing"] == []
    assert "specialist_timeout" not in body["guardrails"]


def test_a_specialist_that_crashes_is_listed_as_missing(client, vector_store):
    use_orchestrator(
        vector_store,
        orchestrator=[
            calls(("save_requirements", REQUIREMENTS)),
            calls(("ask_weather_agent", {"task": "Rain last week"})),
            AIMessage(content="I could not get the weather."),
        ],
        weather=[],  # no scripted reply: the Weather Agent raises
    )

    body = chat(client, "Has it rained on my Minneriya field?")

    assert body["missing"] == ["weather"]


def test_a_fieldsat_tool_that_fails_names_the_specialist_that_needed_it(client, vector_store):
    use_orchestrator(
        vector_store,
        **field_state_replies(SAT_FAIL, "The satellite source is unavailable, so there is no NDVI.", "46 mm of rain."),
    )

    body = chat(client, "How is my field SL-PADDY-SAT-FAIL?")

    assert body["missing"] == ["farm_context"]  # weather worked and is not listed


def test_with_the_market_off_the_market_is_listed_as_missing(client, vector_store):
    use_orchestrator(
        vector_store, market_up=False,
        orchestrator=[
            calls(("ask_market_agent", {"question": "Samba price now"})),
            AIMessage(content="Price information is not available right now."),
        ],
    )

    body = chat(client, "What is the Samba price now?")

    assert body["missing"] == ["market"]


def test_a_week_with_no_data_is_an_answer_not_a_missing_specialist(client, vector_store):
    use_orchestrator(
        vector_store,
        orchestrator=[
            calls(("ask_market_agent", {"question": "Nadu price 20 weeks ago"})),
            AIMessage(content="There is no Nadu price for that week. The data goes back 5 weeks."),
        ],
        market=[
            calls(("get_market_price_context", {"variety": "Nadu", "weeks_ago": 20})),
            AIMessage(content="No data for that week."),
        ],
    )

    body = chat(client, "What was the Nadu price 20 weeks ago?")

    assert body["missing"] == []


def test_failed_tools_ignores_a_tool_that_worked_on_a_retry():
    messages = [
        ToolMessage("boom", tool_call_id="1", name="get_weather_context", status="error"),
        ToolMessage("{}", tool_call_id="2", name="get_weather_context", status="success"),
    ]

    assert failed_tools(messages) == []


def test_missing_specialists_lists_each_name_once():
    events = [("specialist_timeout", "weather"), ("tool_error", "x"), ("specialist_failed", "weather"),
              ("specialist_failed", "market")]

    assert missing_specialists(events) == ["market", "weather"]
    assert missing_specialists([]) == []


# --- The cache -------------------------------------------------------------------------------------------------


class Clock:
    """A clock the test moves by hand."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def make_tool(calls_made, fail_first=False):
    """A read-only tool that counts how often it really runs."""

    async def weather(field_id: str) -> str:
        """Rain for a field."""
        calls_made.append(field_id)
        if fail_first and len(calls_made) == 1:
            raise RuntimeError("FieldSat is down")
        return f"rain for {field_id}"

    return StructuredTool.from_function(coroutine=weather, name="get_weather_context")


def test_the_same_call_twice_runs_the_tool_once():
    runs = []
    tool = cached(make_tool(runs), ToolCache(300))
    events = start_recording()

    first = asyncio.run(tool.coroutine(field_id="A"))
    second = asyncio.run(tool.coroutine(field_id="A"))

    assert first == second
    assert runs == ["A"]
    assert events == [("tool_cache_hit", "get_weather_context")]


def test_different_inputs_are_not_served_from_the_cache():
    runs = []
    tool = cached(make_tool(runs), ToolCache(300))

    asyncio.run(tool.coroutine(field_id="A"))
    asyncio.run(tool.coroutine(field_id="B"))

    assert runs == ["A", "B"]


def test_a_failed_call_is_never_cached():
    runs = []
    tool = cached(make_tool(runs, fail_first=True), ToolCache(300))

    with pytest.raises(RuntimeError):
        asyncio.run(tool.coroutine(field_id="A"))
    result = asyncio.run(tool.coroutine(field_id="A"))

    assert result == "rain for A"
    assert runs == ["A", "A"]  # the second call really ran: the failure was not stored


def test_a_result_expires_after_the_ttl():
    runs, clock = [], Clock()
    tool = cached(make_tool(runs), ToolCache(60, clock=clock))

    asyncio.run(tool.coroutine(field_id="A"))
    clock.now = 59
    asyncio.run(tool.coroutine(field_id="A"))  # still fresh
    clock.now = 61
    asyncio.run(tool.coroutine(field_id="A"))  # expired

    assert runs == ["A", "A"]


def test_a_ttl_of_zero_switches_the_cache_off():
    runs = []
    tool = cached(make_tool(runs), ToolCache(0))

    asyncio.run(tool.coroutine(field_id="A"))
    asyncio.run(tool.coroutine(field_id="A"))

    assert runs == ["A", "A"]


def counting(runs):
    """Wraps a FieldSat tool so `runs` records every time it really runs."""

    def wrap(tool):
        original = tool.coroutine

        async def run(**kwargs):
            runs.append((tool.name, kwargs.get("field_id")))
            return await original(**kwargs)

        return tool.model_copy(update={"coroutine": run})

    return wrap


def weather_turn(field_id):
    """The scripted replies for one 'how much rain?' question on `field_id`."""
    return {
        "orchestrator": [
            calls(("save_requirements", {**REQUIREMENTS, "field_id": field_id})),
            calls(("ask_weather_agent", {"task": "Rain last week and next 48 hours"})),
            AIMessage(content="It rained a lot."),
        ],
        "weather": [
            calls(("get_weather_context", {"field_id": field_id})),
            AIMessage(content="112 mm in the last 7 days."),
        ],
    }


def test_the_same_weather_question_twice_is_served_from_the_cache(client, vector_store):
    runs, cache = [], ToolCache(300)
    wrap = lambda tool: cached(counting(runs)(tool), cache)
    replies = weather_turn(MINNERIYA)

    use_orchestrator(vector_store, wrap_tools=wrap, **replies)
    first = chat(client, "How much rain on my Minneriya field?", thread_id="t1")
    use_orchestrator(vector_store, wrap_tools=wrap, **weather_turn(MINNERIYA))
    second = chat(client, "How much rain on my Minneriya field?", thread_id="t2")

    assert runs.count(("get_weather_context", MINNERIYA)) == 1  # the tool ran once, for two questions
    assert "tool_cache_hit" not in first["guardrails"]
    assert "tool_cache_hit" in second["guardrails"]
    assert second["findings"]["weather"]["data"] == first["findings"]["weather"]["data"]


def test_a_weather_question_for_another_field_is_not_served_from_the_cache(client, vector_store):
    runs, cache = [], ToolCache(300)
    wrap = lambda tool: cached(counting(runs)(tool), cache)

    use_orchestrator(vector_store, wrap_tools=wrap, **weather_turn(MINNERIYA))
    chat(client, "How much rain on my Minneriya field?", thread_id="t1")
    use_orchestrator(vector_store, wrap_tools=wrap, **weather_turn("SL-PADDY-POOR"))
    second = chat(client, "How much rain on my other field?", thread_id="t2")

    assert runs.count(("get_weather_context", MINNERIYA)) == 1
    assert runs.count(("get_weather_context", "SL-PADDY-POOR")) == 1
    assert "tool_cache_hit" not in second["guardrails"]