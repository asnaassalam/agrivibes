"""Pieces shared by every tool: the call timeout and the read-only hints."""

from mcp.types import ToolAnnotations

# anything slower than this is reported to the client as a failed call.
TOOL_TIMEOUT_SECONDS = 30.0

# Hints for the client and the model. They describe the tool; they enforce nothing.
# open_world_hint is False because the data is one closed local file, not the open web.
READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)
