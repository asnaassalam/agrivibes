"""Provider-neutral evidence passed into the frozen MCP semantic layer."""

from datetime import date

from pydantic import BaseModel, ConfigDict


class PriceRow(BaseModel):
    variety: str
    week_start: date
    lkr_price_per_kg: float
    guaranteed_lkr_price_per_kg: float

    model_config = ConfigDict(extra="forbid", frozen=True)
