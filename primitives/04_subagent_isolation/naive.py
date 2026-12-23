"""Naive monolithic single-thread execution baseline.

All exploratory searches, dead-end debugging branches, and verbose sub-task
tool outputs are appended directly into the parent conversation transcript.
This inflates parent context token usage and destabilizes cross-turn prefixes.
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


class NaiveSingleThreadRunner:
    """Appends every child subtask step verbatim into the parent transcript."""

    def __init__(self, parent_system_prompt: str, goal: str, constraints: list[str]) -> None:
        self.parent_system_prompt = parent_system_prompt.strip()
        self.goal = goal
        self.constraints = list(constraints)
        self.messages: list[dict[str, Any]] = [
            {"role": "user", "content": f"Goal: {goal}\nConstraints: {'; '.join(constraints)}"}
        ]
        self._raw_child_tokens = 0
        self._completed = 0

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

    def to_cache_parts(self) -> tuple[str, str]:
        """Return (static_prefix, dynamic_suffix) for KV-cache prefix accounting."""
        # Anti-pattern: parent prefix mixes system prompt + accumulated inline messages.
        static_prefix = self.parent_system_prompt
        if len(self.messages) > 2:
            static_prefix = f"{self.parent_system_prompt}\n[turns={len(self.messages)}]"
        return static_prefix, json_dumps_canonical(self.messages)

    def snapshot(self) -> NaiveSubtaskOutcome:
        serialized = self.parent_system_prompt + "\n" + json_dumps_canonical(self.messages)
        return NaiveSubtaskOutcome(
            parent_messages=list(self.messages),
            parent_tokens=estimate_tokens(serialized),
            total_raw_child_tokens=self._raw_child_tokens,
            subtasks_completed=self._completed,
        )
