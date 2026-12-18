from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from market_mcp.domain.contracts import GuaranteedPrice, PriceQuota
from market_mcp.domain.errors import (
    NoDataForWeekError,
    SourceUnavailableError,
    VarietyNotFoundError,
    source_unavailable_message,
)
from market_mcp.domain.prices import get_guaranteed_price_context as build_guaranteed_price
from market_mcp.domain.prices import get_price_quota_context as build_price_quota
from market_mcp.providers.base import PriceRowEvidenceProvider
from market_mcp.tools.common import READ_ONLY, TOOL_TIMEOUT_SECONDS


def register_market_price_tools(mcp: FastMCP, provider: PriceRowEvidenceProvider) -> None:
    @mcp.tool(
        name="get_market_price_context",
        title="Get market price context",
        annotations=READ_ONLY,
        timeout=TOOL_TIMEOUT_SECONDS,
    )
    async def get_price_quota_context(
        variety: Annotated[
            str,
            Field(
                min_length=1,
                description=(
                    'Paddy variety, for example "Nadu" or "Samba". Required, not '
                    "case-sensitive. If the farmer has not named one, ask them; do not guess."
                ),
            ),
        ],
        weeks_ago: Annotated[
            int,
            Field(
                ge=0,
                description=(
                    "Whole number of weeks before the latest week in the data. "
                    '0 = latest week (use for "now", "current", "this week"), '
                    "1 = last week, 2 = two weeks ago. Default 0. If that week is not "
                    "in the data, the error says how many weeks are available."
                ),
            ),
        ] = 0,
    ) -> PriceQuota:
        """Weekly farm-gate paddy price for one variety, in LKR per kg.

        Use this for what paddy sells for: the price now, last week, or a trend (call it
        several times with different weeks_ago). It needs the variety; if the farmer has
        not said which, ask first and do not guess. Weeks are counted back from the
        latest week in the data, not from today's date, so state the returned week_start
        when answering. The data is a small made-up sample. This returns one week's
        price only. It is not a forecast and does not say whether to sell. For the
        government guaranteed price use get_guaranteed_price_context.
        """

        try:
            return await build_price_quota(variety, weeks_ago, provider)
        except (VarietyNotFoundError, NoDataForWeekError) as error:
            raise ToolError(str(error)) from error
        except SourceUnavailableError as error:
            raise ToolError(source_unavailable_message(error)) from error

    @mcp.tool(
        name="get_guaranteed_price_context",
        title="Get guaranteed price context",
        annotations=READ_ONLY,
        timeout=TOOL_TIMEOUT_SECONDS,
    )
    async def get_guaranteed_price_context(
        variety: Annotated[
            str,
            Field(
                min_length=1,
                description=(
                    'Paddy variety, for example "Nadu" or "Samba". Required, not '
                    "case-sensitive. If the farmer has not named one, ask them; do not guess."
                ),
            ),
        ],
    ) -> GuaranteedPrice:
        """Government guaranteed (minimum) paddy price for one variety, in LKR per kg.

        Call this only when the farmer explicitly asks for the guaranteed price or asks
        whether to sell or wait. Do not call it for a question only about the weekly market
        price. It needs the variety and takes no week: it returns the latest guaranteed
        price in the data, one figure per variety. The data is a small sample; check the
        season before relying on it. For weekly market prices, use get_market_price_context.
        """

        try:
            return await build_guaranteed_price(variety, provider)
        except VarietyNotFoundError as error:
            raise ToolError(str(error)) from error
        except SourceUnavailableError as error:
            raise ToolError(source_unavailable_message(error)) from error
