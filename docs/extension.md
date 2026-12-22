# Extension design note

Two cases were built on top of AgriVibe:

- **Case 1: Market Agent ("The Fifth Specialist")**: farmers can ask for paddy prices, and for sell-or-wait advice that uses the market and the weather.
- **Case 2: Slow and Broken Tools**: a slow or broken specialist no longer stalls or crashes a request, the answer says what is missing, and repeated read-only tool calls are served from a cache.

Evidence for both cases (runner results, 32 manual scenarios with Langfuse traces, failures found) is in [`evaluation.md`](evaluation.md). The diagram is in [`architecture.md`](architecture.md).

---

## Case 1: Market Agent

### The problem
AgriVibe had four specialists (knowledge, weather, farm context, advisory). A farmer who asks "What was the price of Nadu rice last week?" got no useful answer, and a farmer who asks "Should I sell now or wait?" got advice that ignored the price. Prices change every week, so they cannot live in the PDF knowledge base. They need a structured lookup, and the system must never make up a price.

### The design
- **A new MCP server, `market-mcp`** (FastMCP, in its own folder and its own container). It serves a made-up weekly price file (Nadu and Samba, 2 Nov to 7 Dec 2026) through two tools:
  - `get_market_price_context(variety, weeks_ago=0)`: the price for a week, with unit and week start, and the change from earlier weeks.
  - `get_guaranteed_price_context(variety)`: the guaranteed price. Its description says to call it only when the farmer asks for it.
- **A Market Agent** (`agents/market/`): a specialist with only the market tools. It returns a short `Finding` (summary and data), the same shape as the other specialists.
- **An orchestrator tool, `ask_market_agent`**, next to the other four `ask_*_agent` tools.
- **Routing rules in the orchestrator prompt:**
  - a price question calls the Market Agent only;
  - a sell-or-wait question calls the Market Agent and the Weather Agent, then the Advisory Agent;
  - everything else is routed as before.
- **When the market is off:** `ask_market_agent` returns a fixed message, "Price information is not available right now.", with `available: False`, and makes no model call. The orchestrator can only repeat it. A code guard in `ask_advisory_agent` also refuses to give a sell-or-wait verdict when the market finding says `available: False`, so the Advisory Agent never fills the price gap itself.
- **The Advisory Agent prompt** now asks for one market reason and one weather reason in a sell-or-wait answer, and says what is missing when evidence is missing.

### Where it plugs into AgriVibe
| Piece | File or place |
|---|---|
| Market MCP server | `market-mcp/` (new service, port 8002, no published port) |
| Loading the tools at startup | `backend/src/agrivibe/core/mcp.py` (`MarketMCP`, `load_market_mcp`) |
| The specialist | `backend/src/agrivibe/agents/market/` |
| The orchestrator tool and routing | `agents/orchestrator/tools.py`, `prompts.py` |
| Advisory guard and prompt | `agents/advisory/` and `ask_advisory_agent` |
| Wiring | `backend/src/agrivibe/dependencies.py`, `config.py` (`MARKET_MCP_URL`) |
| Container | `compose.yaml` (`market` service with a health check; the backend gets `MARKET_MCP_URL: http://market:8002/mcp`) |

`load_market_mcp` is tolerant: if the market server is not reachable at startup, the backend still starts and `ask_market_agent` uses the fixed unavailable message. FieldSat is different, because the app cannot answer field questions without it, so `load_fieldsat` raises.

### Alternatives considered
1. **Put the prices in the knowledge base as a PDF.** Rejected: prices change weekly, a retrieval hit is not an exact lookup, and a wrong chunk could give a wrong price.
2. **Give the two market tools straight to the orchestrator, with no Market Agent.** Rejected: it breaks the "specialist as a tool" pattern, grows the orchestrator prompt, and the specialist's own limits and guardrails would not apply.
3. **Read the data file inside the backend.** Rejected: the case asks for an MCP server, and a separate service shows how a new data source plugs in without changing the backend.
4. **stdio transport for the MCP server.** Rejected: the backend and the servers run in separate containers, and stdio cannot cross containers. The market server uses HTTP.

### Trade-offs
- One more model call for a price question (the Market Agent), in return for a clean separation and a testable specialist.
- When the farmer does not name the variety, the system asks first instead of guessing. This is safer, but it costs one extra turn (manual scenario M2).
- The unavailable message is fixed text, not written by a model. It is less natural, but it cannot contain an invented number.
- The "no verdict without prices" rule is enforced in code, not only in a prompt. That is stricter, but it adds a code path to maintain.

### Known limitation
The market data is made up and ends on 7 December 2026. Weeks are counted back from the latest week in the file, so "last week" means the latest data week, not the calendar week, and only two varieties (Nadu and Samba) exist. The variety list is also written in the orchestrator prompt, so adding a variety needs a prompt change as well as new data.

---

## Case 2: Slow and Broken Tools

### The problem
Specialists call tools that can be slow (a satellite analysis that takes 20 s) or broken (a provider that returns 503). Before this case, one slow specialist stalled the whole answer, a failed one could surface as an error, and the same read-only call was repeated every time a question was asked again.

### The design
1. **A time limit per specialist.** `SPECIALIST_TIMEOUT_S` (default 30 s, must be greater than 0). Every specialist call in `make_specialist_tools` runs inside `asyncio.wait_for`. On a timeout the specialist returns a `Finding` that says the information "took too long", the orchestrator carries on with the other specialists, and the event `specialist_timeout` is recorded.
2. **A `missing` list in the `/chat` response.** The guardrail events `specialist_timeout` and `specialist_failed` are collected per request, and `ChatService` returns the sorted, unique specialist names (`farm_context`, `weather`, `knowledge`, `advisory`, `market`). The list is empty when everything worked. A failed tool is detected from the specialist's messages (`failed_tools`): if the last tool message is an error, the specialist is recorded as failed. Harmless answers such as "no data for that week" are not counted as failures. The orchestrator prompt tells the model to say which information is missing and never to fill the gap itself.
3. **A cache for read-only tool results** (`core/cache.py`). The key is the tool name plus its inputs (JSON, sorted keys). The lifetime is `TOOL_CACHE_TTL_S` (default 300 s; 0 switches the cache off). A result is stored only after a successful call, so failed calls are never cached. A hit is recorded as the event `tool_cache_hit`. The cache wraps each FieldSat and market tool in `dependencies.py`.
4. **Settings with defaults and clear errors.** Both values are typed fields in `config.py` (`gt=0` and `ge=0`), so an invalid value stops the app at startup with a message that names the setting.

All four events (`specialist_timeout`, `specialist_failed`, `tool_cache_hit`, `tool_errors`) reach Langfuse as scores, so a trace shows which specialist failed and which call came from the cache.

### Where it plugs into AgriVibe
| Piece | File |
|---|---|
| Settings | `backend/src/agrivibe/config.py` |
| Cache | `backend/src/agrivibe/core/cache.py` (new) |
| Timeout, failed-tool detection, fallback findings | `agents/orchestrator/tools.py` |
| Passing the timeout to the tools | `agents/orchestrator/agent.py` |
| `missing` in the response | `models/chat.py`, `service/chatting.py` |
| Wrapping tools with the cache | `dependencies.py` |
| "Say what is missing" rule | `agents/orchestrator/prompts.py` |

### Alternatives considered
1. **One timeout for the whole request.** Rejected: it would throw away the specialists that already finished, so the farmer gets nothing instead of a partial answer. (This choice has a cost, see the limitation.)
2. **A timeout inside each MCP tool call only.** Rejected: the slow part can also be a model call inside the specialist. A limit at the specialist level covers both.
3. **Cache whole specialist answers.** Rejected: the key would be the question text, so two phrasings of the same question would miss. A key made of the tool name and its inputs hits whenever the data requested is the same.

### Trade-offs
- The limit is per specialist, not per request, so it is simple to reason about but the total time can be a multiple of it.
- The cache lives in process memory: it is lost on a restart, and a result can be up to `TOOL_CACHE_TTL_S` old. For rain and satellite readings, five minutes is acceptable. It can be switched off with `TOOL_CACHE_TTL_S=0`.
- A timed-out market specialist returns `available: False`, not an empty finding. That keeps the advisory guard from Case 1 working, so a timeout cannot lead to a sell-or-wait verdict without prices.

### Known limitation
`SPECIALIST_TIMEOUT_S` limits each specialist, not the whole request, and the orchestrator calls specialists one after another. With the limit at 8 s, one slow specialist plus the other specialists and the final model calls took about 19.6 s in total (manual scenario C1), above the 8 to 10 s the case describes.