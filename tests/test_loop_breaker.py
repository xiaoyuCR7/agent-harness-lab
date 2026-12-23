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


def test_record_step_enforces_budget_backoff_and_scoped_reset() -> None:
    hard_mod = load_primitive("05_loop_breaker", "hardened")
    breaker = hard_mod.LoopBreaker(max_identical_failures=2, token_budget=60, base_backoff_sec=0.5)

    d1 = breaker.record_step("run_pytest", {"target": "t.py"}, status="error", output="fail " * 10)
    assert d1.allowed is True
    assert d1.backoff_sec == 0.5
    assert d1.wasted_call is False

    d2 = breaker.record_step("run_pytest", {"target": "t.py"}, status="error", output="fail " * 10)
    assert d2.allowed is True
    assert d2.backoff_sec == 1.0
    assert d2.wasted_call is True
    assert "Repeated error" in d2.hint

    d3 = breaker.record_step("run_pytest", {"target": "t.py"}, status="error", output="fail " * 10)
    assert d3.allowed is False
    assert d3.stop_reason == "circuit_open:identical_failure_limit:run_pytest"

    # File edit clears failure counts, NOT cumulative token budget.
    breaker.reset_failure_counts()
    d4 = breaker.record_step("run_pytest", {"target": "t.py"}, status="ok", output="x" * 200)
    assert d4.allowed is False
    assert d4.stop_reason == "circuit_open:token_budget_exceeded"
