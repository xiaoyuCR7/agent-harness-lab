"""Tests for Primitive 04: Subagent context isolation."""

from __future__ import annotations

import json
from pathlib import Path

from primitives import load_primitive
from primitives._common import CachePrefixTracker

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "subagent_tasks.json"


def test_subagent_isolation_shrinks_parent_without_strawman_invalidation() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    naive_mod = load_primitive("04_subagent_isolation", "naive")
    hard_mod = load_primitive("04_subagent_isolation", "hardened")

    naive = naive_mod.NaiveSingleThreadRunner(
        data["parent_system_prompt"],
        data["goal"],
        data["constraints"],
        parent_token_budget=2_500,
    )
    hard = hard_mod.IsolatedSubagentRunner(
        data["parent_system_prompt"],
        data["goal"],
        data["constraints"],
        parent_token_budget=2_500,
    )
    n_cache = CachePrefixTracker()
    h_cache = CachePrefixTracker()

    for idx, subtask in enumerate(data["subtasks"], start=1):
        naive.run_subtask(subtask)
        handoff = hard.run_subtask(subtask)
        assert handoff.worktree_id == subtask["worktree_id"]
        n_prefix, n_dyn = naive.to_cache_parts()
        h_prefix, h_dyn = hard.to_cache_parts()
        # Honest baseline: neither runner injects fake [turns=N] into static_prefix.
        assert n_prefix == data["parent_system_prompt"].strip()
        assert h_prefix == data["parent_system_prompt"].strip()
        n_cache.record(idx, n_prefix, n_dyn)
        h_cache.record(idx, h_prefix, h_dyn)

    n_snap = naive.snapshot()
    h_snap = hard.snapshot()
    assert n_cache.invalidations == 0
    assert h_cache.invalidations == 0
    assert n_snap.budget_overflows > 0
    assert h_snap.budget_overflows == 0
    assert h_snap.parent_tokens < n_snap.parent_tokens
    assert h_snap.signal_ratio > n_snap.signal_ratio
    assert h_snap.subtasks_completed == len(data["subtasks"])


def test_subagent_parallel_fan_out_preserves_deterministic_order() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    hard_mod = load_primitive("04_subagent_isolation", "hardened")

    seq = hard_mod.IsolatedSubagentRunner(
        data["parent_system_prompt"],
        data["goal"],
        data["constraints"],
        parent_token_budget=2_500,
    )
    par = hard_mod.IsolatedSubagentRunner(
        data["parent_system_prompt"],
        data["goal"],
        data["constraints"],
        parent_token_budget=2_500,
    )

    for subtask in data["subtasks"]:
        seq.run_subtask(subtask)
    par_handoffs = par.run_subtasks_parallel(data["subtasks"], max_workers=3)

    s_snap = seq.snapshot()
    p_snap = par.snapshot()
    assert [h.task for h in par_handoffs] == [st["name"] for st in data["subtasks"]]
    assert p_snap.handoff_packets == s_snap.handoff_packets
    assert p_snap.parent_tokens == s_snap.parent_tokens
    assert p_snap.total_raw_child_tokens == s_snap.total_raw_child_tokens
    assert p_snap.budget_overflows == 0
