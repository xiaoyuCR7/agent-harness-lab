"""Tests for Primitive 05: Loop breaker."""

from __future__ import annotations

import json
from pathlib import Path

from primitives import load_primitive

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "loop_trace.json"


def test_canonical_fingerprint_ignores_key_order() -> None:
    hard_mod = load_primitive("05_loop_breaker", "hardened")
    fp_a = hard_mod.canonical_call_fingerprint("run_pytest", {"target": "t.py", "timeout": 5})
    fp_b = hard_mod.canonical_call_fingerprint("run_pytest", {"timeout": 5, "target": "t.py"})
    assert fp_a == fp_b


def test_loop_breaker_stops_doom_loop_and_emits_hints() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    naive_mod = load_primitive("05_loop_breaker", "naive")
    hard_mod = load_primitive("05_loop_breaker", "hardened")

    n_res = naive_mod.NaiveRetryLoop().run_trace(data["events"])
    h_res = hard_mod.LoopBreaker(max_identical_failures=2, token_budget=2_000).run_trace(
        data["events"]
    )
    assert n_res.stopped_by_breaker is False
    assert h_res.stopped_by_breaker is True
    assert h_res.wasted_calls < n_res.wasted_calls
    assert h_res.wasted_tokens < n_res.wasted_tokens
    assert h_res.recovery_hints
    assert h_res.backoff_schedule_sec == [0.5, 1.0]
