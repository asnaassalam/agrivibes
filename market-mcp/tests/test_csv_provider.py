"""The CSV provider: reading, converting types, and failing cleanly."""

from datetime import date
from pathlib import Path

import pytest

from market_mcp.domain.errors import SourceUnavailableError
from market_mcp.providers.csv_provider import CSVPriceEvidenceProvider

HEADER = "variety,week_start,lkr_price_per_kg,guaranteed_lkr_price_per_kg\n"


def provider_for(tmp_path: Path, body: str, header: str = HEADER) -> CSVPriceEvidenceProvider:
    path = tmp_path / "prices.csv"
    path.write_text(header + body, encoding="utf-8")
    return CSVPriceEvidenceProvider(path)


async def test_rows_come_back_as_typed_objects(tmp_path: Path) -> None:
    provider = provider_for(tmp_path, "Nadu,2026-11-02,104,120\n")
    rows = await provider.read_price_rows("Nadu")
    assert rows[0].week_start == date(2026, 11, 2)
    assert isinstance(rows[0].lkr_price_per_kg, float)
    assert rows[0].guaranteed_lkr_price_per_kg == 120


async def test_only_the_asked_variety_is_returned_ignoring_case_and_spaces(tmp_path: Path) -> None:
    provider = provider_for(tmp_path, "Nadu,2026-11-02,104,120\nSamba,2026-11-02,114,130\n")
    rows = await provider.read_price_rows("  nADU ")
    assert [r.variety for r in rows] == ["Nadu"]


async def test_an_unknown_variety_is_an_empty_list_not_an_error(tmp_path: Path) -> None:
    provider = provider_for(tmp_path, "Nadu,2026-11-02,104,120\n")
    assert await provider.read_price_rows("Keeri") == []


async def test_available_varieties_are_sorted_and_keep_their_spelling(tmp_path: Path) -> None:
    provider = provider_for(
        tmp_path, "Samba,2026-11-02,114,130\nNadu,2026-11-02,104,120\nNadu,2026-11-09,105,120\n"
    )
    assert await provider.get_available_varieties() == ["Nadu", "Samba"]


async def test_a_missing_file_is_source_unavailable(tmp_path: Path) -> None:
    provider = CSVPriceEvidenceProvider(tmp_path / "nope.csv")
    with pytest.raises(SourceUnavailableError):
        await provider.read_price_rows("Nadu")
    with pytest.raises(SourceUnavailableError):
        await provider.get_available_varieties()


async def test_a_bad_date_is_source_unavailable(tmp_path: Path) -> None:
    provider = provider_for(tmp_path, "Nadu,not-a-date,104,120\n")
    with pytest.raises(SourceUnavailableError):
        await provider.read_price_rows("Nadu")


async def test_a_bad_price_is_source_unavailable(tmp_path: Path) -> None:
    provider = provider_for(tmp_path, "Nadu,2026-11-02,abc,120\n")
    with pytest.raises(SourceUnavailableError):
        await provider.read_price_rows("Nadu")


async def test_a_wrong_header_is_source_unavailable(tmp_path: Path) -> None:
    provider = provider_for(tmp_path, "Nadu,2026-11-02,104,120\n", header="variety,week\n")
    with pytest.raises(SourceUnavailableError):
        await provider.read_price_rows("Nadu")


async def test_the_real_data_file_has_six_weeks_for_each_variety() -> None:
    provider = CSVPriceEvidenceProvider()
    assert len(await provider.read_price_rows("Nadu")) == 6
    assert len(await provider.read_price_rows("Samba")) == 6
    assert await provider.get_available_varieties() == ["Nadu", "Samba"]
