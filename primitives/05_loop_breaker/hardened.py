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


@dataclass(frozen=True)
class LoopGuardDecision:
    """Decision returned by LoopBreaker.record_step() for a single tool call."""

    allowed: bool
    stop_reason: str | None
    hint: str
    backoff_sec: float | None
    wasted_call: bool
    step_tokens: int
    recovered: bool = False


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
        self._failure_counts: Counter[str] = Counter()
        self._error_sig_counts: Counter[str] = Counter()
        self._cumulative_tokens: int = 0
        self.backoff_schedule: list[float] = []
        self.recovery_hints: list[str] = []
        self.last_stop_reason: str | None = None

    def _compute_backoff(self, repeat_count: int) -> float:
        return min(self.max_backoff_sec, self.base_backoff_sec * (2 ** max(0, repeat_count - 1)))

    def reset_failure_counts(self) -> None:
        """Clear repeated-failure counters (e.g., after a file edit) while keeping token budget."""
        self._failure_counts.clear()
        self._error_sig_counts.clear()

    def reset(self) -> None:
        """Reset all breaker state, including cumulative token budget and history."""
        self.reset_failure_counts()
        self._cumulative_tokens = 0
        self.backoff_schedule.clear()
        self.recovery_hints.clear()
        self.last_stop_reason = None

    def record_step(
        self,
        tool: str,
        args: dict[str, Any],
        status: str = "ok",
        output: str = "",
        *,
        is_recovery: bool = False,
    ) -> LoopGuardDecision:
        """Evaluate and record one tool call against failure, backoff, and token budgets."""
        norm_args = args if isinstance(args, dict) else {"raw": str(args)}
        fp = canonical_call_fingerprint(tool, norm_args)
        step_tokens = estimate_tokens(f"{tool} {json_dumps_canonical(norm_args)} {output}")

        if self._failure_counts[fp] >= self.max_identical_failures:
            reason = f"circuit_open:identical_failure_limit:{tool}"
            hint = (
                f"Blocked repeated failing call to '{tool}' (fp={fp[:8]}). "
                "Inspect previous error output, change arguments, or pivot to another tool."
            )
            self.last_stop_reason = reason
            self.recovery_hints.append(hint)
            return LoopGuardDecision(
                allowed=False,
                stop_reason=reason,
                hint=hint,
                backoff_sec=None,
                wasted_call=False,
                step_tokens=step_tokens,
            )

        if self._cumulative_tokens + step_tokens > self.token_budget:
            reason = "circuit_open:token_budget_exceeded"
            hint = (
                f"Stopped loop at token budget ({self.token_budget}). "
                "Summarize progress and ask for narrowed scope."
            )
            self.last_stop_reason = reason
            self.recovery_hints.append(hint)
            return LoopGuardDecision(
                allowed=False,
                stop_reason=reason,
                hint=hint,
                backoff_sec=None,
                wasted_call=False,
                step_tokens=step_tokens,
            )

        self._cumulative_tokens += step_tokens

        if status == "error":
            err_sig = sha256_prefix(f"{tool}:{output.strip()}", length=12)
            wasted = self._failure_counts[fp] > 0
            self._failure_counts[fp] += 1
            self._error_sig_counts[err_sig] += 1
            delay = self._compute_backoff(self._failure_counts[fp])
            self.backoff_schedule.append(delay)
            hint = ""
            if self._failure_counts[fp] == self.max_identical_failures:
                hint = (
                    f"Repeated error detected for '{tool}' ({self._failure_counts[fp]}x). "
                    "Next identical attempt will be blocked."
                )
                self.recovery_hints.append(hint)
            return LoopGuardDecision(
                allowed=True,
                stop_reason=None,
                hint=hint,
                backoff_sec=delay,
                wasted_call=wasted,
                step_tokens=step_tokens,
            )

        return LoopGuardDecision(
            allowed=True,
            stop_reason=None,
            hint="",
            backoff_sec=None,
            wasted_call=False,
            step_tokens=step_tokens,
            recovered=bool(is_recovery),
        )

    def run_trace(self, events: list[dict[str, Any]]) -> HardenedLoopResult:
        """Replay a sequence of tool calls and enforce circuit-breaker guardrails."""
        self.reset()
        total_calls = 0
        failed_calls = 0
        wasted_calls = 0
        wasted_tokens = 0
        stopped = False
        stop_reason: str | None = None
        recovered = False

        for event in events:
            tool = str(event.get("tool", "unknown"))
            args = event.get("args", {})
            output = str(event.get("output", ""))
            status = str(event.get("status", "ok"))
            decision = self.record_step(
                tool,
                args,
                status=status,
                output=output,
                is_recovery=bool(event.get("is_recovery")),
            )
            if not decision.allowed:
                stopped = True
                stop_reason = decision.stop_reason
                break

            total_calls += 1
            if status == "error":
                failed_calls += 1
                if decision.wasted_call:
                    wasted_calls += 1
                    wasted_tokens += decision.step_tokens
            elif decision.recovered:
                recovered = True

        return HardenedLoopResult(
            total_calls=total_calls,
            failed_calls=failed_calls,
            wasted_calls=wasted_calls,
            wasted_tokens=wasted_tokens,
            stopped_by_breaker=stopped,
            stop_reason=stop_reason,
            recovered=recovered,
            backoff_schedule_sec=list(self.backoff_schedule),
            recovery_hints=list(self.recovery_hints),
        )
