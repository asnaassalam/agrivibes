"""Price rules: pick the right week for a variety. No file or MCP code lives here."""

from market_mcp.domain.contracts import GuaranteedPrice, PriceQuota
from market_mcp.domain.errors import (
    NoDataForWeekError,
    VarietyNotFoundError,
    variety_not_found,
    week_not_found,
)
from market_mcp.domain.evidence import PriceRow
from market_mcp.providers.base import PriceRowEvidenceProvider


async def load_rows_newest_first(
    variety: str, provider: PriceRowEvidenceProvider
) -> list[PriceRow]:
    """All weekly rows for a variety, newest first. Raises VarietyNotFoundError if none."""

    price_data_rows = await provider.read_price_rows(variety)

    if not price_data_rows:
        available_varieties = await provider.get_available_varieties()
        raise VarietyNotFoundError(variety_not_found(variety, available_varieties))

    return sorted(
        price_data_rows, key=lambda price_data_row: price_data_row.week_start, reverse=True
    )


async def get_price_quota_context(
    variety: str, weeks_ago: int, provider: PriceRowEvidenceProvider
) -> PriceQuota:
    """Price for the week `weeks_ago` weeks before the latest week in the data (0 = latest)."""

    newest_date_first = await load_rows_newest_first(variety, provider)

    if weeks_ago >= len(newest_date_first):
        raise NoDataForWeekError(
            week_not_found(newest_date_first[0].variety, weeks_ago, len(newest_date_first))
        )

    return PriceQuota(
        variety=newest_date_first[weeks_ago].variety,
        week_start=newest_date_first[weeks_ago].week_start,
        weeks_ago=weeks_ago,
        lkr_price_per_kg=newest_date_first[weeks_ago].lkr_price_per_kg,
    )


async def get_guaranteed_price_context(
    variety: str, provider: PriceRowEvidenceProvider
) -> GuaranteedPrice:
    """Guaranteed price from the latest week in the data."""

    newest_date_first = await load_rows_newest_first(variety, provider)

    return GuaranteedPrice(
        variety=newest_date_first[0].variety,
        guaranteed_lkr_price_per_kg=newest_date_first[0].guaranteed_lkr_price_per_kg,
    )
