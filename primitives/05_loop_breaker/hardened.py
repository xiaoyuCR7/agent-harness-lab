"""Hardened control-loop breaker with fingerprinting, backoff, and budget caps.

Incorporates late-2026 harness practices:
1. Canonicalized `(tool, args)` SHA-256 fingerprinting catches duplicate calls
   even when JSON key ordering or whitespace varies.
2. Repeated-error detection triggers bounded exponential backoff and injects an
   actionable recovery hint steering the agent to change strategy.
3. Hard circuit breaker stops runaway doom loops once identical failures exceed
   `max_identical_failures` or cumulative wasted tokens breach `token_budget`.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from primitives._common import estimate_tokens, json_dumps_canonical, sha256_prefix


def canonical_call_fingerprint(tool: str, args: dict[str, Any]) -> str:
    """Compute a deterministic fingerprint insensitive to dict key ordering."""
    payload = f"{tool}:{json_dumps_canonical(args)}"
    return sha256_prefix(payload, length=16)


@dataclass
class HardenedLoopResult:
    """Recorded metrics from executing a tool trace with loop-breaker guards."""

    total_calls: int
    failed_calls: int
    wasted_calls: int
    wasted_tokens: int
    stopped_by_breaker: bool
    stop_reason: str | None
    recovered: bool
    backoff_schedule_sec: list[float] = field(default_factory=list)
    recovery_hints: list[str] = field(default_factory=list)


class LoopBreaker:
    """Prevents doom loops via fingerprinting, error counting, backoff, and caps."""

    def __init__(
        self,
        max_identical_failures: int = 2,
        token_budget: int = 2_000,
        base_backoff_sec: float = 0.5,
        max_backoff_sec: float = 8.0,
    ) -> None:
        self.max_identical_failures = max_identical_failures
        self.token_budget = token_budget
        self.base_backoff_sec = base_backoff_sec
        self.max_backoff_sec = max_backoff_sec

    def _compute_backoff(self, repeat_count: int) -> float:
        return min(self.max_backoff_sec, self.base_backoff_sec * (2 ** max(0, repeat_count - 1)))

    def run_trace(self, events: list[dict[str, Any]]) -> HardenedLoopResult:
        """Replay a sequence of tool calls and enforce circuit-breaker guardrails."""
        failure_counts: Counter[str] = Counter()
        error_sig_counts: Counter[str] = Counter()
        total_calls = 0
        failed_calls = 0
        wasted_calls = 0
        wasted_tokens = 0
        cumulative_tokens = 0
        stopped = False
        stop_reason: str | None = None
        recovered = False
        backoff_schedule: list[float] = []
        hints: list[str] = []

        for event in events:
            tool = str(event.get("tool", "unknown"))
            args = event.get("args", {})
            if not isinstance(args, dict):
                args = {"raw": str(args)}
            output = str(event.get("output", ""))
            status = str(event.get("status", "ok"))
            fp = canonical_call_fingerprint(tool, args)
            step_tokens = estimate_tokens(f"{tool} {json_dumps_canonical(args)} {output}")

            # Block duplicate call immediately once circuit is tripped for that fingerprint.
            if failure_counts[fp] >= self.max_identical_failures:
                stopped = True
                stop_reason = f"circuit_open:identical_failure_limit:{tool}"
                hints.append(
                    f"Blocked repeated failing call to '{tool}' (fp={fp[:8]}). "
                    "Inspect previous error output, change arguments, or pivot to another tool."
                )
                break

            if cumulative_tokens + step_tokens > self.token_budget:
                stopped = True
                stop_reason = "circuit_open:token_budget_exceeded"
                hints.append(
                    f"Stopped loop at token budget ({self.token_budget}). "
                    "Summarize progress and ask for narrowed scope."
                )
                break

            total_calls += 1
            cumulative_tokens += step_tokens

            if status == "error":
                failed_calls += 1
                err_sig = sha256_prefix(f"{tool}:{output.strip()}", length=12)
                if failure_counts[fp] > 0:
                    wasted_calls += 1
                    wasted_tokens += step_tokens
                failure_counts[fp] += 1
                error_sig_counts[err_sig] += 1

                if failure_counts[fp] >= 1:
                    delay = self._compute_backoff(failure_counts[fp])
                    backoff_schedule.append(delay)
                    if failure_counts[fp] == self.max_identical_failures:
                        hints.append(
                            f"Repeated error detected for '{tool}' ({failure_counts[fp]}x). "
                            "Next identical attempt will be blocked."
                        )
            elif event.get("is_recovery"):
                recovered = True

        return HardenedLoopResult(
            total_calls=total_calls,
            failed_calls=failed_calls,
            wasted_calls=wasted_calls,
            wasted_tokens=wasted_tokens,
            stopped_by_breaker=stopped,
            stop_reason=stop_reason,
            recovered=recovered,
            backoff_schedule_sec=backoff_schedule,
            recovery_hints=hints,
        )
