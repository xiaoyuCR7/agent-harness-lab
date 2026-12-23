"""Hardened deferred tool discovery with append-only cache-stable loading.

Incorporates late-2026 harness practices (e.g. Claude's tool search with
defer_loading=true and deterministic prefix serialization):
1. Only a minimal `tool_search` meta-tool (plus optional pinned core tools)
   lives in the frozen front-of-prefix tool array.
2. All other tools remain deferred until searched via BM25-style keyword
   matching (or regex fallback).
3. Discovered schemas are appended into the dynamic conversation suffix rather
   than mutating the static prefix, preserving KV-cache prefix hits even when
   new tools appear mid-session.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from primitives._common import estimate_tokens, json_dumps_canonical

_WORD_RE = re.compile(r"[a-z0-9]+")

TOOL_SEARCH_SCHEMA: dict[str, Any] = {
    "name": "tool_search",
    "description": "Search deferred tools by natural-language query (BM25) or regex pattern.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "mode": {"type": "string", "enum": ["bm25", "regex"]},
            "limit": {"type": "integer", "default": 5},
        },
        "required": ["query"],
    },
}


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


@dataclass
class HardenedToolTurn:
    """Serialized tool payload for one turn under deferred discovery."""

    static_tools_json: str
    dynamic_context: str
    loaded_tool_names: list[str]
    discovered_this_turn: list[str]
    schema_tokens: int


@dataclass
class HardenedToolRegistry:
    """Deferred tool catalog with frozen prefix and BM25/regex discovery."""

    tools: list[dict[str, Any]]
    pinned_names: set[str] = field(default_factory=set)
    default_limit: int = 4

    def __post_init__(self) -> None:
        self._catalog: dict[str, dict[str, Any]] = {}
        self._doc_tokens: dict[str, list[str]] = {}
        self._discovered_order: list[str] = []
        self._discovered_set: set[str] = set()

        for tool in sorted(self.tools, key=lambda t: str(t["name"])):
            self._index_tool(tool)

        # Freeze the front-of-prefix tool array once at session initialization.
        pinned = [TOOL_SEARCH_SCHEMA]
        for name in sorted(self.pinned_names):
            if name in self._catalog:
                pinned.append(self._catalog[name])
        self._frozen_prefix_json = json_dumps_canonical(pinned)

    def _index_tool(self, tool: dict[str, Any]) -> None:
        name = str(tool["name"])
        self._catalog[name] = tool
        props = tool.get("input_schema", {}).get("properties", {})
        prop_text = " ".join(
            f"{k} {v.get('description', '')}" for k, v in props.items() if isinstance(v, dict)
        )
        searchable = f"{name.replace('_', ' ')} {tool.get('description', '')} {prop_text}"
        self._doc_tokens[name] = _tokenize(searchable)

    def register_dynamic_tool(self, tool: dict[str, Any]) -> None:
        """Add a mid-session tool to the deferred index without mutating the prefix."""
        self._index_tool(tool)

    def search(self, query: str, mode: str = "bm25", limit: int | None = None) -> list[str]:
        """Return matching deferred tool names ordered by relevance."""
        max_results = limit if limit is not None else self.default_limit
        if max_results <= 0:
            return []

        if mode == "regex":
            pattern = re.compile(query, re.IGNORECASE)
            matches = [
                name
                for name in sorted(self._catalog)
                if pattern.search(name)
                or pattern.search(str(self._catalog[name].get("description", "")))
            ]
            return matches[:max_results]

        # Standard BM25 scoring over deferred catalog.
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []

        n_docs = len(self._doc_tokens)
        avgdl = sum(len(t) for t in self._doc_tokens.values()) / max(1, n_docs)
        k1, b = 1.2, 0.75

        df: Counter[str] = Counter()
        for tokens in self._doc_tokens.values():
            for token in set(tokens):
                df[token] += 1

        scores: list[tuple[float, str]] = []
        for name, tokens in self._doc_tokens.items():
            if name in self.pinned_names:
                continue
            tf = Counter(tokens)
            dl = len(tokens)
            score = 0.0
            for qt in q_tokens:
                if tf[qt] == 0:
                    continue
                idf = math.log((n_docs - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0)
                denom = tf[qt] + k1 * (1.0 - b + b * dl / max(1.0, avgdl))
                score += idf * (tf[qt] * (k1 + 1.0)) / denom
            if score > 0.0:
                scores.append((score, name))

        scores.sort(key=lambda pair: (-pair[0], pair[1]))
        return [name for _, name in scores[:max_results]]

    def build_turn_payload(
        self,
        user_query: str,
        search_query: str | None = None,
        mode: str = "bm25",
        limit: int | None = None,
    ) -> HardenedToolTurn:
        """Return frozen prefix plus append-only newly discovered tool schemas."""
        newly_discovered: list[str] = []
        if search_query:
            for name in self.search(search_query, mode=mode, limit=limit):
                if name not in self._discovered_set:
                    self._discovered_set.add(name)
                    self._discovered_order.append(name)
                    newly_discovered.append(name)

        # Append discovered tool definitions in deterministic discovery order.
        append_blocks = [
            {"tool_reference": name, "schema": self._catalog[name]}
            for name in self._discovered_order
        ]
        append_json = json_dumps_canonical(append_blocks) if append_blocks else ""
        dynamic_context = f"{append_json}\n{user_query}" if append_json else user_query

        loaded = ["tool_search", *sorted(self.pinned_names), *self._discovered_order]
        schema_tokens = estimate_tokens(self._frozen_prefix_json) + estimate_tokens(append_json)
        return HardenedToolTurn(
            static_tools_json=self._frozen_prefix_json,
            dynamic_context=dynamic_context,
            loaded_tool_names=loaded,
            discovered_this_turn=newly_discovered,
            schema_tokens=schema_tokens,
        )
