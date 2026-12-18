"""Frozen AgriVibe market tool output contracts."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class StrictContract(BaseModel):
    """Base model that forbids fields outside the frozen application contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class PriceQuota(StrictContract):
    variety: str = Field(description="Variety as stored in the data, for example Nadu.")
    week_start: date = Field(
        description="First day of the week this price is for. Quote it in the answer."
    )
    weeks_ago: int = Field(description="0 = latest week in the data.")
    lkr_price_per_kg: float = Field(description="Farm-gate paddy price, LKR per kg.")


class GuaranteedPrice(StrictContract):
    variety: str = Field(description="Variety as stored in the data.")
    guaranteed_lkr_price_per_kg: float = Field(
        description="Government guaranteed paddy price, LKR per kg."
    )
