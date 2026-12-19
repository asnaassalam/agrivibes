"""A small time-limited cache for read-only tool results (Case 2).

FieldSat and the Market server only read data, so asking twice gives the same answer for a while. The cache
sits around each tool: the key is the tool name plus its arguments, the lifetime is TOOL_CACHE_TTL_S, and a
failed call is never stored, because a failing tool raises before the result reaches `set`.
"""

import json
import time
from collections.abc import Callable

from langchain.tools import BaseTool

from agrivibe.core.guardrails import record

_MISS = object()


class ToolCache:
    """Keeps results for `ttl_s` seconds. A `ttl_s` of 0 stores nothing.

    Args:
        ttl_s: How long a result is reused, in seconds.
        clock: Returns the time in seconds. Tests pass a fake one, so they never sleep.
    """

    def __init__(self, ttl_s: float, clock: Callable[[], float] = time.monotonic):
        self.ttl_s = ttl_s
        self._clock = clock
        self._items: dict[tuple[str, str], tuple[float, object]] = {}

    def get(self, key: tuple[str, str]) -> object:
        """Returns the stored result, or the module's `_MISS` marker if there is none or it expired."""
        item = self._items.get(key)
        if item is None:
            return _MISS
        expires_at, value = item
        if self._clock() >= expires_at:
            del self._items[key]
            return _MISS
        return value

    def set(self, key: tuple[str, str], value: object) -> None:
        """Stores a result for `ttl_s` seconds."""
        if self.ttl_s > 0:
            self._items[key] = (self._clock() + self.ttl_s, value)


def cached(tool: BaseTool, cache: ToolCache) -> BaseTool:
    """Returns a copy of an MCP tool that serves repeated calls from the cache.

    Args:
        tool: A LangChain tool from the MCP adapter.
        cache: The cache shared by all tools.

    Returns:
        A tool with the same name, description and arguments. A cache hit is recorded as `tool_cache_hit`.
    """
    original = tool.coroutine  # type: ignore[attr-defined]

    async def run(**kwargs):
        key = (tool.name, json.dumps(kwargs, sort_keys=True, default=str))
        hit = cache.get(key)
        if hit is not _MISS:
            record("tool_cache_hit", tool.name)
            return hit
        result = await original(**kwargs)  # a failed call raises here, so it is never stored
        cache.set(key, result)
        return result

    return tool.model_copy(update={"coroutine": run})