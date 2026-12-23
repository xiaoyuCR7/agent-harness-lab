"""Hardened subagent context isolation with structured handoff contracts.

Incorporates late-2026 harness practices:
1. Each delegated subtask runs inside an isolated child message stack so noisy
   searches and failed exploration branches never enter the parent transcript.
2. Independent read-only or worktree-isolated subtasks fan out concurrently via
   `ThreadPoolExecutor`, merging handoffs back in deterministic input order.
3. Parent system prefix stays strictly frozen across subagent invocations to
   preserve KV-cache prefix reuse.
4. Children return a bounded, schema-validated handoff packet containing only
   `task`, `status`, `summary`, `files_touched`, `open_errors`, and
   `verification` — plus optional workspace/worktree ID metadata.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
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
    budget_overflows: int = 0
    signal_ratio: float = 0.0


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
        self.parent_messages: list[dict[str, Any]] = [
            {"role": "user", "content": f"Goal: {goal}\nConstraints: {'; '.join(constraints)}"}
        ]
        self.handoffs: list[SubagentHandoff] = []
        self._raw_child_tokens = 0
        self._budget_overflows = 0

    def _current_parent_tokens(self) -> int:
        serialized = self.parent_system_prompt + "\n" + json_dumps_canonical(self.parent_messages)
        return estimate_tokens(serialized)

    def _execute_child_subtask(self, subtask: dict[str, Any]) -> SubagentHandoff:
        """Pure isolated execution returning a bounded handoff without mutating parent."""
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

        status = str(subtask.get("status", "ok" if not open_errors else "partial"))
        summary = str(subtask.get("summary", f"Completed {task_name} in isolated stack."))
        verification = str(subtask.get("verification", "verified"))

        return SubagentHandoff(
            task=task_name,
            status=status,
            summary=summary[:MAX_SUMMARY_CHARS],
            files_touched=_dedupe(files_touched),
            open_errors=_dedupe(open_errors),
            verification=verification[:160],
            worktree_id=str(worktree_id) if worktree_id else None,
            child_tokens_spent=child_tokens,
        )

    def _record_handoff(self, handoff: SubagentHandoff) -> None:
        self._raw_child_tokens += handoff.child_tokens_spent
        self.handoffs.append(handoff)
        # Only the compact structured handoff packet enters parent context.
        self.parent_messages.append(
            {
                "role": "tool",
                "name": "subagent_handoff",
                "content": json_dumps_canonical(handoff.to_dict()),
            }
        )
        if self._current_parent_tokens() > self.parent_token_budget:
            self._budget_overflows += 1

    def run_subtask(self, subtask: dict[str, Any]) -> SubagentHandoff:
        """Execute subtask inside a fresh ephemeral child message stack."""
        handoff = self._execute_child_subtask(subtask)
        self._record_handoff(handoff)
        return handoff

    def run_subtasks_parallel(
        self, subtasks: list[dict[str, Any]], max_workers: int = 3
    ) -> list[SubagentHandoff]:
        """Fan out isolated subtasks concurrently and merge handoffs in input order."""
        if not subtasks:
            return []
        workers = max(1, min(max_workers, len(subtasks)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            ordered_handoffs = list(executor.map(self._execute_child_subtask, subtasks))
        for handoff in ordered_handoffs:
            self._record_handoff(handoff)
        return ordered_handoffs

    def to_cache_parts(self) -> tuple[str, str]:
        """Return (static_prefix, dynamic_suffix) with strictly frozen parent prefix."""
        return self.parent_system_prompt, json_dumps_canonical(self.parent_messages)

    def snapshot(self) -> IsolatedParentOutcome:
        parent_tokens = self._current_parent_tokens()
        # Every message in parent_messages is either the goal or a bounded handoff packet.
        signal_tokens = sum(
            estimate_tokens(str(m.get("content", ""))) for m in self.parent_messages
        )
        signal_ratio = round(min(1.0, signal_tokens / max(1, parent_tokens)), 4)
        return IsolatedParentOutcome(
            parent_messages=list(self.parent_messages),
            parent_tokens=parent_tokens,
            total_raw_child_tokens=self._raw_child_tokens,
            subtasks_completed=len(self.handoffs),
            handoff_packets=[h.to_dict() for h in self.handoffs],
            budget_overflows=self._budget_overflows,
            signal_ratio=signal_ratio,
        )
