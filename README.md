# AgriVibe

AgriVibe is an advisory app for farmers in Sri Lanka. A farmer asks a question in plain words. An orchestrator agent asks specialist agents (knowledge, weather, farm context, market, advisory) and answers from their evidence.
 
## My work on this fork 
 
I built two extensions on top of the course project. Both are merged into `main` and run on AWS EC2 with Docker Compose.
 
| Case | What it adds |
|---|---|
| **Case 1: Market Agent, "The Fifth Specialist"** | A new MCP server, [`market-mcp`](market-mcp/README.md) (made-up weekly Nadu and Samba prices), a **Market Agent** and an `ask_market_agent` tool. A price question goes to the Market Agent only. A sell-or-wait question uses the market and the weather, then the Advisory Agent. With the market off, the answer says price information is unavailable and never makes up a price. |
| **Case 2: Slow and Broken Tools** | A **time limit per specialist** (`SPECIALIST_TIMEOUT_S`), a **`missing` list** in the `/chat` response that names specialists that failed or timed out, and a **cache for read-only tool results** (`TOOL_CACHE_TTL_S`, failed calls are never cached). |

Read more:
 
- [`docs/extension.md`](docs/extension.md): the problem, the design, where it plugs in, alternatives, trade-offs and a known limitation, for each case
- [`docs/architecture.md`](docs/architecture.md): the extended architecture diagram and the request flow
- [`docs/evaluation.md`](docs/evaluation.md): eval runner results, 32 manual scenarios with Langfuse traces, the failures found and what changed
- [`docs/deployment.md`](docs/deployment.md): how to redeploy from scratch on EC2, the failure tests and the teardown plan
- [`backend/README.md`](backend/README.md): the backend build log, including the two cases (Steps 15 and 16)

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Docker with Compose v2
- OpenAI and Pinecone API keys
- Copernicus Data Space OAuth client credentials
- Optional: Langfuse keys, for tracing

## Services and ports
 
| Service | Folder | Port | Notes |
|---|---|---|---|
| frontend | `frontend/` | 7860 | The only port published by `compose.yaml` |
| backend | `backend/` | 8000 | FastAPI: orchestrator, specialists, `POST /chat` |
| fieldsat | `fieldsat/` | 8001 | FieldSat MCP server. Live Copernicus and Open-Meteo data; `--demo` gives fixed numbers and the slow and failing demo fields |
| market | `market-mcp/` | 8002 | Market MCP server (Case 1). Inside the Compose network only |
 
## Environment variables
 
Docker Compose reads one `.env` file at the repository root. For a local run, each service also has its own `.env.example`. **Never commit a real `.env`.**
 
| Variable | Default | What it does |
|---|---|---|
| `OPENAI_API_KEY`, `PINECONE_API_KEY` | none, required | Model and knowledge-base access |
| `COPERNICUS_CLIENT_ID`, `COPERNICUS_CLIENT_SECRET` | none, required for live FieldSat | Satellite data |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | none | Tracing. The app runs without them |
| `LANGFUSE_ENVIRONMENT` | `development`; Compose sets `production` | Separates local and deployed traces |
| `CHAT_MODEL` | `openai:gpt-6-luna` | The chat model |
| `JUDGE_MODEL` | `openai:gpt-6.1-terra` | The model that grades the evals. It is a different model from the chat model, to reduce self-preference bias |
| `MODERATION` | `true` | Input moderation |
| `FRONTEND_PORT` | `7860` | Published frontend port |
| **`MARKET_MCP_URL`** | `http://127.0.0.1:8002/mcp`; Compose sets `http://market:8002/mcp` | Where the backend finds the market server (Case 1) |
| **`SPECIALIST_TIMEOUT_S`** | `30` | Seconds a specialist may take before the turn carries on without it. Must be greater than 0 (Case 2) |
| **`TOOL_CACHE_TTL_S`** | `300` | Seconds a read-only tool result is reused. `0` switches the cache off. Must be 0 or more (Case 2) |
 
An invalid value for `SPECIALIST_TIMEOUT_S` or `TOOL_CACHE_TTL_S` stops the backend at startup with an error that names the setting.

## Run locally

```bash
cd fieldsat
uv sync
cp .env.example .env
uv run fieldsat --transport http --port 8001
```

```bash
cd market-mcp
uv sync
uv run uvicorn market_mcp.asgi:app --port 8002      # MCP endpoint: http://127.0.0.1:8002/mcp
```

```bash
cd backend
uv sync
cp .env.example .env
uv run fastapi dev
```

```bash
cd frontend
uv sync
cp .env.example .env
AGRIVIBE_BACKEND_MODE=lesson2 uv run python app.py
```

The backend starts even if the market server is not running. Then a price question answers "Price information is not available right now."

## Run with Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

The app runs at http://localhost:7860.

## Tests

```bash
cd backend && uv run pytest
cd frontend && uv run pytest
cd fieldsat && uv run pytest
cd market-mcp && uv run pytest -q       # the market server's tests
```
