"""The price rules, tested with a fake provider: no file, no MCP."""

import pytest

from market_mcp.domain.errors import NoDataForWeekError, VarietyNotFoundError
from market_mcp.domain.prices import get_guaranteed_price_context, get_price_quota_context
from tests.fake_price_provider import ROWS, FakePriceProvider


async def test_weeks_ago_zero_is_the_latest_week() -> None:
    quote = await get_price_quota_context("Nadu", 0, FakePriceProvider())
    assert quote.week_start.isoformat() == "2026-12-07"
    assert quote.lkr_price_per_kg == 111
    assert quote.weeks_ago == 0


async def test_weeks_ago_counts_back_from_the_latest_week() -> None:
    quote = await get_price_quota_context("Nadu", 1, FakePriceProvider())
    assert quote.week_start.isoformat() == "2026-11-30"
    assert quote.lkr_price_per_kg == 110


async def test_the_oldest_week_is_still_valid() -> None:
    quote = await get_price_quota_context("Nadu", 2, FakePriceProvider())
    assert quote.lkr_price_per_kg == 108


async def test_the_order_of_the_rows_does_not_matter() -> None:
    provider = FakePriceProvider(list(reversed(ROWS)))
    quote = await get_price_quota_context("Nadu", 0, provider)
    assert quote.week_start.isoformat() == "2026-12-07"


async def test_variety_is_matched_ignoring_case_and_spaces_and_returned_as_stored() -> None:
    quote = await get_price_quota_context("  nADU ", 0, FakePriceProvider())
    assert quote.variety == "Nadu"


async def test_a_week_beyond_the_data_says_how_many_weeks_exist() -> None:
    with pytest.raises(NoDataForWeekError, match="Use 0 to 2"):
        await get_price_quota_context("Nadu", 3, FakePriceProvider())


async def test_an_unknown_variety_lists_the_available_ones() -> None:
    with pytest.raises(VarietyNotFoundError, match="Nadu, Samba"):
        await get_price_quota_context("Keeri", 0, FakePriceProvider())


async def test_guaranteed_price_comes_from_the_latest_week() -> None:
    price = await get_guaranteed_price_context("Samba", FakePriceProvider())
    assert price.variety == "Samba"
    assert price.guaranteed_lkr_price_per_kg == 130


async def test_guaranteed_price_for_an_unknown_variety_is_an_error() -> None:
    with pytest.raises(VarietyNotFoundError):
        await get_guaranteed_price_context("Keeri", FakePriceProvider())
