from market_mcp.providers.csv_provider import CSVPriceEvidenceProvider
from market_mcp.server import create_server

app = create_server(CSVPriceEvidenceProvider()).http_app(stateless_http=True, json_response=True)
