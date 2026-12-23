"""Naive unbounded blind retry loop baseline.

Retries failing tool calls blindly without argument fingerprinting, backoff,
repeated-error detection, or token/step budgets—leading to classic "doom loops"
and runaway token burn.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from primitives._common import estimate_tokens


@dataclass
class NaiveLoopResult:
    """Recorded metrics from executing a tool trace without loop protection."""

    total_calls: int
    failed_calls: int
    wasted_calls: int
    wasted_tokens: int
    stopped_by_breaker: bool
    recovered: bool
    recovery_hints: list[str] = field(default_factory=list)


class NaiveRetryLoop:
    """Executes every event blindly up to a high safety cap."""

    def __init__(self, max_raw_steps: int = 50) -> None:
        self.max_raw_steps = max_raw_steps

    def run_trace(self, events: list[dict[str, Any]]) -> NaiveLoopResult:
        total = 0
        failed = 0
        wasted_calls = 0
        wasted_tokens = 0
        seen_failures: set[tuple[str, str]] = set()
        recovered = False

        for event in events[: self.max_raw_steps]:
            total += 1
            tool = str(event.get("tool", "unknown"))
            args_str = str(event.get("args", {}))
            output = str(event.get("output", ""))
            status = str(event.get("status", "ok"))

            if status == "error":
                failed += 1
                key = (tool, args_str)
                if key in seen_failures:
                    wasted_calls += 1
                    wasted_tokens += estimate_tokens(f"{tool} {args_str} {output}")
                else:
                    seen_failures.add(key)
            elif event.get("is_recovery"):
                recovered = True

        return NaiveLoopResult(
            total_calls=total,
            failed_calls=failed,
            wasted_calls=wasted_calls,
            wasted_tokens=wasted_tokens,
            stopped_by_breaker=False,
            recovered=recovered,
        )
