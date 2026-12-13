"""A fake price provider for tests: the same two methods as the real one, no file."""

from datetime import date

from market_mcp.domain.evidence import PriceRow


def row(variety: str, week_start: date, price: float, guaranteed: float) -> PriceRow:
    return PriceRow(
        variety=variety,
        week_start=week_start,
        lkr_price_per_kg=price,
        guaranteed_lkr_price_per_kg=guaranteed,
    )


ROWS = [
    row("Nadu", date(2026, 12, 7), 111, 120),
    row("Nadu", date(2026, 11, 30), 110, 120),
    row("Nadu", date(2026, 11, 23), 108, 120),
    row("Samba", date(2026, 12, 7), 122, 130),
]


class FakePriceProvider:
    def __init__(self, rows: list[PriceRow] | None = None) -> None:
        self.rows = ROWS if rows is None else rows

    async def read_price_rows(self, input_variety: str) -> list[PriceRow]:
        wanted = input_variety.strip().lower()
        return [r for r in self.rows if r.variety.lower() == wanted]

    async def get_available_varieties(self) -> list[str]:
        return sorted({r.variety for r in self.rows})
