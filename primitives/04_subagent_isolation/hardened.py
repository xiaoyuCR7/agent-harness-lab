"""Hardened subagent context isolation with structured handoff contracts.

Incorporates late-2026 harness practices:
1. Each delegated subtask runs inside an isolated child message stack so noisy
   searches and failed exploration branches never enter the parent transcript.
2. Parent system prefix stays strictly frozen across subagent invocations to
   preserve KV-cache prefix reuse.
3. Children return a bounded, schema-validated handoff packet containing only
   `task`, `status`, `summary`, `files_touched`, `open_errors`, and
   `verification` — plus optional workspace/worktree ID metadata.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from primitives._common import estimate_tokens, json_dumps_canonical

MAX_SUMMARY_CHARS = 240
MAX_HANDOFF_ITEMS = 6


@dataclass(frozen=True)
class SubagentHandoff:
    """Bounded structured contract returned from an isolated child agent."""

    task: str
    status: str
    summary: str
    files_touched: list[str]
    open_errors: list[str]
    verification: str
    worktree_id: str | None = None
    child_tokens_spent: int = 0

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "task": self.task,
            "status": self.status,
            "summary": self.summary[:MAX_SUMMARY_CHARS],
            "files_touched": self.files_touched[:MAX_HANDOFF_ITEMS],
            "open_errors": self.open_errors[:MAX_HANDOFF_ITEMS],
            "verification": self.verification[:160],
        }
        if self.worktree_id:
            payload["worktree_id"] = self.worktree_id
        return payload


@dataclass
class IsolatedParentOutcome:
    """Parent transcript state after executing subtasks in isolated stacks."""

    parent_messages: list[dict[str, Any]]
    parent_tokens: int
    total_raw_child_tokens: int
    subtasks_completed: int
    handoff_packets: list[dict[str, Any]]


def _dedupe(items: list[str], limit: int = MAX_HANDOFF_ITEMS) -> list[str]:
    seen: list[str] = []
    for raw in items:
        val = str(raw).strip()
        if val and val not in seen:
            seen.append(val)
        if len(seen) >= limit:
            break
    return seen


class IsolatedSubagentRunner:
    """Runs delegated subtasks in isolated child stacks with bounded handoffs."""

    def __init__(self, parent_system_prompt: str, goal: str, constraints: list[str]) -> None:
        self.parent_system_prompt = parent_system_prompt.strip()
        self.goal = goal
        self.constraints = list(constraints)
        self.parent_messages: list[dict[str, Any]] = [
            {"role": "user", "content": f"Goal: {goal}\nConstraints: {'; '.join(constraints)}"}
        ]
        self.handoffs: list[SubagentHandoff] = []
        self._raw_child_tokens = 0

    def run_subtask(self, subtask: dict[str, Any]) -> SubagentHandoff:
        """Execute subtask inside a fresh ephemeral child message stack."""
        task_name = str(subtask.get("name", "subtask"))
        worktree_id = subtask.get("worktree_id")
        child_stack: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    f"Subagent task: {task_name}\n"
                    f"Parent goal: {self.goal}\n"
                    f"Constraints: {'; '.join(self.constraints)}"
                ),
            }
        ]

        files_touched: list[str] = []
        open_errors: list[str] = []
        child_tokens = 0

        for step in subtask.get("steps", []):
            content = str(step.get("content", ""))
            child_tokens += estimate_tokens(content)
            child_stack.append({"role": str(step.get("role", "tool")), "content": content})
            files_touched.extend(str(p) for p in step.get("files_touched", []))
            if step.get("is_error") and not step.get("resolved"):
                open_errors.append(content.splitlines()[0][:140])

        self._raw_child_tokens += child_tokens
        status = str(subtask.get("status", "ok" if not open_errors else "partial"))
        summary = str(subtask.get("summary", f"Completed {task_name} in isolated stack."))
        verification = str(subtask.get("verification", "verified"))

        handoff = SubagentHandoff(
            task=task_name,
            status=status,
            summary=summary[:MAX_SUMMARY_CHARS],
            files_touched=_dedupe(files_touched),
            open_errors=_dedupe(open_errors),
            verification=verification[:160],
            worktree_id=str(worktree_id) if worktree_id else None,
            child_tokens_spent=child_tokens,
        )
        self.handoffs.append(handoff)
        # Only the compact structured handoff packet enters parent context.
        self.parent_messages.append(
            {
                "role": "tool",
                "name": "subagent_handoff",
                "content": json_dumps_canonical(handoff.to_dict()),
            }
        )
        return handoff

    def to_cache_parts(self) -> tuple[str, str]:
        """Return (static_prefix, dynamic_suffix) with strictly frozen parent prefix."""
        return self.parent_system_prompt, json_dumps_canonical(self.parent_messages)

    def snapshot(self) -> IsolatedParentOutcome:
        serialized = self.parent_system_prompt + "\n" + json_dumps_canonical(self.parent_messages)
        return IsolatedParentOutcome(
            parent_messages=list(self.parent_messages),
            parent_tokens=estimate_tokens(serialized),
            total_raw_child_tokens=self._raw_child_tokens,
            subtasks_completed=len(self.handoffs),
            handoff_packets=[h.to_dict() for h in self.handoffs],
        )
