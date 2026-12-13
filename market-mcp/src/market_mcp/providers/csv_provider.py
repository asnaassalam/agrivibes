import csv
from pathlib import Path

from market_mcp.domain.errors import SourceUnavailableError
from market_mcp.domain.evidence import PriceRow

DEFAULT_PRICE_PATH = Path(__file__).resolve().parent.parent / "data" / "madeup_prices.csv"


def is_similar_variety(input_variety: str, data_variety: str) -> bool:
    return input_variety.strip().lower() == data_variety.strip().lower()


class CSVPriceEvidenceProvider:
    def __init__(self, path: Path = DEFAULT_PRICE_PATH) -> None:
        self.path = path

    async def read_price_rows(self, input_variety: str) -> list[PriceRow]:
        try:
            with open(self.path, newline="", encoding="utf-8") as file:
                data = csv.DictReader(file)
                return [
                    PriceRow(
                        variety=row["variety"].strip(),
                        week_start=row["week_start"],
                        lkr_price_per_kg=row["lkr_price_per_kg"],
                        guaranteed_lkr_price_per_kg=row["guaranteed_lkr_price_per_kg"],
                    )
                    for row in data
                    if is_similar_variety(input_variety, row["variety"])
                ]
        except (OSError, KeyError, ValueError) as error:
            raise SourceUnavailableError(f"cannot read {self.path.name}: {error}") from error

    async def get_available_varieties(self) -> list[str]:
        varieties = set()
        try:
            with open(self.path, newline="", encoding="utf-8") as file:
                data = csv.DictReader(file)
                for row in data:
                    varieties.add(row["variety"].strip())
            return sorted(varieties)
        except (OSError, KeyError, ValueError) as error:
            raise SourceUnavailableError(f"cannot read {self.path.name}: {error}") from error
