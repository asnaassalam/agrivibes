# Market price MCP (server)

Paddy prices for AgriVibe, served over MCP with [FastMCP](https://gofastmcp.com). It answers two
questions for a variety such as Nadu or Samba:

| Kind | Name | What it gives |
|---|---|---|
| tool | `get_market_price_context` | The weekly farm-gate paddy price, in LKR per kg, for the latest week or an earlier one |
| tool | `get_guaranteed_price_context` | The government guaranteed paddy price, in LKR per kg |

Both tools are read-only. They report numbers from the data file. They do not forecast and they
do not say whether to sell: that judgement belongs to the Advisory Agent. The guaranteed-price tool says in its description that it is called only when the farmer asks for the guaranteed price, so a plain price question does not pull it in.

> **The weekly prices are made up.** They come from a small sample file
> (`src/market_mcp/data/madeup_prices.csv`) written for this project, not from a market source.
> The guaranteed prices are set to match published Sri Lankan guaranteed-price announcements.
> Check the season before relying on them.

## What a call looks like

`get_market_price_context(variety="Nadu")` returns the latest week in the data:

```json
{"variety": "Nadu", "week_start": "2026-12-07", "weeks_ago": 0, "lkr_price_per_kg": 111.0}
```

`get_market_price_context(variety="Nadu", weeks_ago=2)` returns the price two weeks before the latest week. `get_guaranteed_price_context(variety="Samba")` returns:

```json
{"variety": "Samba", "guaranteed_lkr_price_per_kg": 130.0}
```

## Rules to know

- **A variety is always required.** There is no "all varieties" answer. If the farmer has not said which variety, the agent asks first and the tool is not called.
- **Weeks are counted back from the latest week in the data, not from today's date.** `weeks_ago=0` is the latest week, `1` is the week before, and so on. This keeps the server working as time passes. Every answer includes `week_start`, so the week is always stated.
- **Variety matching ignores case and spaces.** `nadu` and `" Nadu "` both find `Nadu`.
- **Failures are explicit.** The server never guesses a price. When a lookup fails, the tool returns an error message the agent can read:

| Situation | What the tool returns |
|---|---|
| Variety not in the data | `VARIETY_NOT_FOUND: No price data for 'Keeri'. Available varieties: Nadu, Samba` |
| Week not in the data | `NO_DATA_FOR_WEEK: Nadu has 6 weeks of data, so weeks_ago=9 is not available. Use 0 to 5.` |
| Data file missing or unreadable | `PRICE SOURCE UNAVAILABLE (503): Price data could not be read: ...` |
| `variety` missing or empty, or `weeks_ago` below 0 | A validation error, before the tool runs |

## The data file

`src/market_mcp/data/madeup_prices.csv`: 2 varieties (Nadu, Samba) by 6 weeks (Mondays from 2 Nov to 7 Dec 2026), 12 rows.

| Column | Meaning |
|---|---|
| `variety` | Paddy variety |
| `week_start` | First day of the week, `YYYY-MM-DD` |
| `lkr_price_per_kg` | Farm-gate paddy price that week, LKR per kg (made up) |
| `guaranteed_lkr_price_per_kg` | Government guaranteed price, LKR per kg |

The guaranteed-price tool reads the value from the latest week's row.

## How the code is laid out

```
src/market_mcp/
├── domain/        the rules. No MCP and no file reading in here.
│   ├── contracts.py   what the tools return: PriceQuota, GuaranteedPrice
│   ├── evidence.py    one raw data row: PriceRow
│   ├── errors.py      the domain errors and their messages
│   └── prices.py      pick the right week, newest first, raise errors
├── providers/     where the data comes from
│   ├── base.py        the promise every provider keeps (a Protocol)
│   └── csv_provider.py  reads the CSV file
├── tools/         the MCP tools
│   ├── common.py      timeout and read-only hints
│   └── price_tools.py the two tools, and the errors turned into ToolError
├── data/          madeup_prices.csv
├── server.py      create_server(provider): one FastMCP object with the tools registered
└── asgi.py        the web app that uvicorn and Docker start
```

Read it from the outside in: `asgi.py` then `server.py` then `tools/` then `domain/` then `providers/`. The MCP layer is thin. The rules in `domain/` would work the same without MCP.

The provider is passed in rather than created inside the tools. Only `asgi.py` knows the data is a CSV file. Tests pass a small fake provider, and a real price API would only need a new provider class.

## Run

```bash
uv sync
uv run uvicorn market_mcp.asgi:app --port 8002     # MCP endpoint: http://127.0.0.1:8002/mcp
```

The server is stateless and answers with plain JSON, so it works behind a proxy and each tool call stands alone.

With Docker, from this folder:

```bash
docker build -t market-mcp .
docker run --rm -p 8002:8002 market-mcp
```

## Connecting it to AgriVibe

AgriVibe's backend loads the two tools at startup, the same way it loads FieldSat's. It reads the server's URL from `MARKET_URL`. Inside Docker Compose the service is called `market`, listens on port 8002 and publishes no port to the host, so only other containers can reach it:

```
MARKET_URL=http://market:8002/mcp
```

If the market server is off, the backend still starts and the Market Agent tells the farmer that price information is unavailable. It never invents a price.

## Checks

```bash
uv run ruff check src tests
uv run pytest
uv run python scripts/smoke_mcp.py        # with the server running on port 8002
```

The tests use a fake provider for the rules and call the tools through a real MCP client, so they need no network and no keys.

## Known limitations

- The data is a made-up sample that ends on 7 Dec 2026. After that date, "now" means "the latest week in the file", and the answer says which week that is.
- Two varieties only, and weeks are counted by position, so the file must have one row per week with no gaps.