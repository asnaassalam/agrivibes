"""Async provider contracts implemented by live services and test doubles."""

from typing import Protocol

from market_mcp.domain.evidence import PriceRow


class PriceRowEvidenceProvider(Protocol):
    async def read_price_rows(self, input_variety: str) -> list[PriceRow]: ...

    async def get_available_varieties(self) -> list[str]: ...
