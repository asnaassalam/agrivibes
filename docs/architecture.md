# Architecture

This diagram shows AgriVibe after Case 1 (Market Agent) and Case 2 (timeouts, `missing` list, tool cache).

- Green parts: Case 1 (Market Agent - 5th specialist)
- Purple parts: Case 2 (Slow and Broken Tools)
- Blue parts: The existing AgriVibe.

![AgriVibe architecture, extended with Case 1 and Case 2](images/agrivibes_architecture.drawio.svg)

## How a request flows

1. The farmer asks a question in the frontend. Only the frontend port (7860) is open to the internet. The backend (8000), FieldSat (8001) and the market server (8002) are reachable only inside the Compose network.
2. The orchestrator reads the question and decides which specialists to call, using the routing rules in its prompt: a price question goes to the Market Agent only, a sell-or-wait question goes to the Market and Weather Agents and then the Advisory Agent.
3. Each specialist call has a time limit (`SPECIALIST_TIMEOUT_S`). If a specialist times out or its tool fails, the orchestrator continues without it, and the specialist's name goes into the `missing` list.
4. Read-only tool calls to FieldSat and the market server go through the tool cache. A repeated call with the same tool name and inputs inside `TOOL_CACHE_TTL_S` seconds is served from memory. Failed calls are never stored.
5. The orchestrator writes the answer. If the market was off or timed out, the Advisory Agent does not give a sell-or-wait verdict.
6. The backend returns the answer with `tools_called`, `findings`, `guardrails` and `missing`, and sends the trace and its scores (`specialist_failed`, `specialist_timeout`, `tool_cache_hit`, `tool_errors`) to Langfuse.

## What is new

| Part | Case |
|---|---|
| Market MCP server (`market-mcp`, port 8002) and the Market Agent | Case 1 |
| `ask_market_agent` tool and the routing rules | Case 1 |
| No-verdict guard in `ask_advisory_agent` when prices are unavailable | Case 1 |
| Per-specialist time limit | Case 2 |
| `missing` list in the `/chat` response | Case 2 |
| Tool cache (`core/cache.py`) | Case 2 |