"""Tests for Primitive 02: Lazy tool schema loading."""

from __future__ import annotations

import json
from pathlib import Path

from primitives import load_primitive
from primitives._common import CachePrefixTracker

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "tool_catalog_40.json"


def test_deferred_discovery_reduces_tokens_and_preserves_prefix() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    naive_mod = load_primitive("02_lazy_tool_schema", "naive")
    hard_mod = load_primitive("02_lazy_tool_schema", "hardened")

    naive = naive_mod.NaiveToolRegistry(data["tools"])
    hard = hard_mod.HardenedToolRegistry(
        data["tools"], pinned_names=set(data["pinned_names"]), default_limit=3
    )

    n_cache = CachePrefixTracker()
    h_cache = CachePrefixTracker()

    n_t1 = naive.build_turn_payload("check git diff")
    h_t1 = hard.build_turn_payload("check git diff", search_query="git diff")
    n_cache.record(1, n_t1.static_tools_json, n_t1.dynamic_context)
    h_cache.record(1, h_t1.static_tools_json, h_t1.dynamic_context)

    assert h_t1.schema_tokens < n_t1.schema_tokens
    assert "git_diff" in h_t1.discovered_this_turn

    # Register dynamic tool mid-session: naive breaks prefix, hardened keeps it frozen.
    naive.register_dynamic_tool(data["dynamic_tool"])
    hard.register_dynamic_tool(data["dynamic_tool"])

    n_t2 = naive.build_turn_payload("scan secrets")
    h_t2 = hard.build_turn_payload("scan secrets", search_query="scan secrets")
    n_cache.record(2, n_t2.static_tools_json, n_t2.dynamic_context)
    h_cache.record(2, h_t2.static_tools_json, h_t2.dynamic_context)

    assert n_cache.invalidations == 1
    assert h_cache.invalidations == 0
    assert "sec_scan_secrets" in h_t2.discovered_this_turn


def test_regex_search_mode() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    hard_mod = load_primitive("02_lazy_tool_schema", "hardened")
    hard = hard_mod.HardenedToolRegistry(data["tools"], default_limit=5)
    matches = hard.search(r"^db_", mode="regex")
    assert matches
    assert all(name.startswith("db_") for name in matches)
