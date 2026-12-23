"""Tests for Primitive 01: Context compaction."""

from __future__ import annotations

import json
from pathlib import Path

from primitives import load_primitive
from primitives._common import CachePrefixTracker

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "refactoring_session.json"


def test_hardened_preserves_anchors_and_fires_hook() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    naive_mod = load_primitive("01_context_compaction", "naive")
    hard_mod = load_primitive("01_context_compaction", "hardened")

    hook_events: list[dict[str, object]] = []
    naive = naive_mod.NaiveCompactor(
        data["system_prompt"], data["token_budget"], data["keep_last_n"]
    )
    hard = hard_mod.HardenedCompactor(
        data["system_prompt"],
        data["token_budget"],
        data["keep_last_n"],
        pre_compact_hook=lambda ev: hook_events.append(ev) or {"ok": True},
    )

    n_res = naive.compact(data["messages"], turn_metadata={"timestamp": "2026-12-23T11:20:00Z"})
    h_res = hard.compact(data["messages"], turn_metadata={"timestamp": "2026-12-23T11:20:00Z"})

    assert n_res.compacted is True
    assert h_res.compacted is True
    assert len(hook_events) == 1
    assert h_res.hook_payload == {"ok": True}

    n_text = n_res.render_text()
    h_text = h_res.render_text()

    # Naive loses original constraints; hardened preserves them.
    for marker in data["required_constraint_markers"]:
        assert marker not in n_text
        assert marker in h_text

    # Hardened keeps all modified files, open unresolved error, and active skill.
    for path in data["required_file_markers"]:
        assert path in h_text
    assert "AssertionError" in h_text
    assert "safe-refactor" in h_res.anchors.active_skills
    # Resolved TypeError should not be persisted as an open error.
    assert not any("TypeError" in e for e in h_res.anchors.open_errors)


def test_frozen_prefix_avoids_cache_invalidations() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    naive_mod = load_primitive("01_context_compaction", "naive")
    hard_mod = load_primitive("01_context_compaction", "hardened")

    naive = naive_mod.NaiveCompactor(
        data["system_prompt"], data["token_budget"], data["keep_last_n"]
    )
    hard = hard_mod.HardenedCompactor(
        data["system_prompt"], data["token_budget"], data["keep_last_n"]
    )

    n_cache = CachePrefixTracker()
    h_cache = CachePrefixTracker()
    for i in range(1, 5):
        meta = {"timestamp": f"2026-12-23T11:0{i}:00Z"}
        n_res = naive.compact(data["messages"][:i], turn_metadata=meta)
        h_res = hard.compact(data["messages"][:i], turn_metadata=meta)
        n_cache.record(i, *n_res.to_cache_parts())
        h_cache.record(i, *h_res.to_cache_parts())

    assert n_cache.invalidations == 3
    assert h_cache.invalidations == 0
