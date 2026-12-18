"""Domain errors translated into MCP tool errors by the server boundary."""


class SourceUnavailableError(RuntimeError):
    """The price data could not be read."""


class VarietyNotFoundError(RuntimeError):
    """No price row exists for the requested variety."""


class NoDataForWeekError(RuntimeError):
    """The variety has fewer weeks of data than the request needs."""


def variety_not_found(variety: str, available_varieties: list[str]) -> str:
    return (
        f"VARIETY_NOT_FOUND: No price data for '{variety}'. "
        f"Available varieties: {', '.join(available_varieties)}"
    )


def week_not_found(variety: str, weeks_ago: int, weeks_available: int) -> str:
    return (
        f"NO_DATA_FOR_WEEK: {variety} has {weeks_available} weeks of data, so "
        f"weeks_ago={weeks_ago} is not available. Use 0 to {weeks_available - 1}."
    )


def source_unavailable_message(error: SourceUnavailableError) -> str:
    return f"PRICE SOURCE UNAVAILABLE (503): Price data could not be read: {error}"
