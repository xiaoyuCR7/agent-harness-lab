"""Naive eager tool-schema injection baseline.

Injects every tool's full JSON schema into the front-of-prefix system payload on
every turn. When a new MCP server connects mid-session, tools are inserted in
registration order, inflating token cost and invalidating the KV-cache prefix.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from primitives._common import estimate_tokens


@dataclass
class NaiveToolTurn:
    """Serialized tool payload for one turn under eager injection."""

    static_tools_json: str
    dynamic_context: str
    loaded_tool_names: list[str]
    schema_tokens: int


class NaiveToolRegistry:
    """Eagerly serializes all registered tool schemas on every turn."""

    def __init__(self, tools: list[dict[str, Any]]) -> None:
        # Preserve raw insertion order (non-canonical when dynamic servers register).
        self._tools: list[dict[str, Any]] = list(tools)

    def register_dynamic_tool(self, tool: dict[str, Any]) -> None:
        """Register an additional tool mid-session (mutates the front prefix!)."""
        self._tools.append(tool)

    def build_turn_payload(self, user_query: str) -> NaiveToolTurn:
        """Return full catalog JSON in the prefix alongside the user query."""
        # Non-sorted list insertion at the front mirrors naive MCP host behavior.
        import json

        tools_json = json.dumps(self._tools, separators=(",", ":"), ensure_ascii=True)
        return NaiveToolTurn(
            static_tools_json=tools_json,
            dynamic_context=user_query,
            loaded_tool_names=[str(t["name"]) for t in self._tools],
            schema_tokens=estimate_tokens(tools_json),
        )
