"""Naive monolithic single-thread execution baseline.

All exploratory searches, dead-end debugging branches, and verbose sub-task
tool outputs are appended directly into the parent conversation transcript.
This inflates parent context token usage, dilutes signal-to-noise ratio, and
overflows the parent working token budget — without artificially injecting
volatile turn counters into the static system prefix.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from primitives._common import estimate_tokens, json_dumps_canonical


@dataclass
class NaiveSubtaskOutcome:
    """Parent transcript state after running subtasks inline."""

    parent_messages: list[dict[str, Any]]
    parent_tokens: int
    total_raw_child_tokens: int
    subtasks_completed: int
    handoff_packets: list[dict[str, Any]] = field(default_factory=list)
    budget_overflows: int = 0
    signal_ratio: float = 0.0


class NaiveSingleThreadRunner:
    """Appends every child subtask step verbatim into the parent transcript."""

    def __init__(
        self,
        parent_system_prompt: str,
        goal: str,
        constraints: list[str],
        parent_token_budget: int = 2_500,
    ) -> None:
        self.parent_system_prompt = parent_system_prompt.strip()
        self.goal = goal
        self.constraints = list(constraints)
        self.parent_token_budget = parent_token_budget
        self.messages: list[dict[str, Any]] = [
            {"role": "user", "content": f"Goal: {goal}\nConstraints: {'; '.join(constraints)}"}
        ]
        self._raw_child_tokens = 0
        self._completed = 0
        self._budget_overflows = 0

    def _current_parent_tokens(self) -> int:
        serialized = self.parent_system_prompt + "\n" + json_dumps_canonical(self.messages)
        return estimate_tokens(serialized)

    def run_subtask(self, subtask: dict[str, Any]) -> None:
        """Inline all exploration steps and dead-end tool outputs into parent history."""
        task_name = str(subtask.get("name", "subtask"))
        self.messages.append({"role": "assistant", "content": f"Starting subtask: {task_name}"})
        for step in subtask.get("steps", []):
            role = str(step.get("role", "tool"))
            content = str(step.get("content", ""))
            self._raw_child_tokens += estimate_tokens(content)
            self.messages.append({"role": role, "content": f"[{task_name}] {content}"})
        self._completed += 1
        if self._current_parent_tokens() > self.parent_token_budget:
            self._budget_overflows += 1

    def to_cache_parts(self) -> tuple[str, str]:
        """Return (static_prefix, dynamic_suffix) honestly without strawman mutations."""
        return self.parent_system_prompt, json_dumps_canonical(self.messages)

    def snapshot(self) -> NaiveSubtaskOutcome:
        parent_tokens = self._current_parent_tokens()
        # Only the initial goal/constraints message is high-signal; raw grep dumps are noise.
        signal_tokens = estimate_tokens(str(self.messages[0]["content"]))
        signal_ratio = round(min(1.0, signal_tokens / max(1, parent_tokens)), 4)
        return NaiveSubtaskOutcome(
            parent_messages=list(self.messages),
            parent_tokens=parent_tokens,
            total_raw_child_tokens=self._raw_child_tokens,
            subtasks_completed=self._completed,
            budget_overflows=self._budget_overflows,
            signal_ratio=signal_ratio,
        )
