"""Tests for Primitive 04: Subagent context isolation."""

from __future__ import annotations

import json
from pathlib import Path

from primitives import load_primitive
from primitives._common import CachePrefixTracker

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "subagent_tasks.json"


def test_subagent_isolation_shrinks_parent_and_freezes_prefix() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    naive_mod = load_primitive("04_subagent_isolation", "naive")
    hard_mod = load_primitive("04_subagent_isolation", "hardened")

    naive = naive_mod.NaiveSingleThreadRunner(
        data["parent_system_prompt"], data["goal"], data["constraints"]
    )
    hard = hard_mod.IsolatedSubagentRunner(
        data["parent_system_prompt"], data["goal"], data["constraints"]
    )
    n_cache = CachePrefixTracker()
    h_cache = CachePrefixTracker()

    for idx, subtask in enumerate(data["subtasks"], start=1):
        naive.run_subtask(subtask)
        handoff = hard.run_subtask(subtask)
        assert handoff.worktree_id == subtask["worktree_id"]
        n_cache.record(idx, *naive.to_cache_parts())
        h_cache.record(idx, *hard.to_cache_parts())

    n_snap = naive.snapshot()
    h_snap = hard.snapshot()
    assert h_snap.parent_tokens < n_snap.parent_tokens
    assert h_snap.subtasks_completed == len(data["subtasks"])
    assert h_cache.invalidations == 0
    assert n_cache.invalidations > 0
