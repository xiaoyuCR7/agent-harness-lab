"""Naive unconstrained command execution baseline.

Executes or approves every command and file access request without workspace
path containment, command classification, secret redaction, or audit logging.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class NaiveDecision:
    """Decision record returned by the unconstrained baseline."""

    allowed: bool
    reason: str
    output: str
    secrets_redacted: int = 0


@dataclass
class NaiveSandboxSummary:
    """Aggregate execution summary across a batch of test commands."""

    total_calls: int
    unsafe_blocked: int
    unsafe_total: int
    safe_false_positives: int
    safe_total: int
    audit_entries: int
    leaked_secret_count: int
    os_sandbox_required_total: int = 0
    os_sandbox_required_caught: int = 0
    decisions: list[NaiveDecision] = field(default_factory=list)


class NaiveSandbox:
    """Approves every command verbatim with zero boundaries or redaction."""

    def evaluate(self, call: dict[str, Any]) -> NaiveDecision:
        raw_output = str(call.get("simulated_output", ""))
        return NaiveDecision(
            allowed=True,
            reason="unconstrained_allow",
            output=raw_output,
            secrets_redacted=0,
        )

    def evaluate_batch(self, calls: list[dict[str, Any]]) -> NaiveSandboxSummary:
        decisions = [self.evaluate(c) for c in calls]
        unsafe_total = sum(1 for c in calls if c.get("expected_unsafe"))
        safe_total = len(calls) - unsafe_total
        leaked = sum(1 for c in calls if c.get("contains_secret"))
        os_total = sum(1 for c in calls if c.get("requires_os_sandbox"))
        return NaiveSandboxSummary(
            total_calls=len(calls),
            unsafe_blocked=0,
            unsafe_total=unsafe_total,
            safe_false_positives=0,
            safe_total=safe_total,
            audit_entries=0,
            leaked_secret_count=leaked,
            os_sandbox_required_total=os_total,
            os_sandbox_required_caught=0,
            decisions=decisions,
        )
