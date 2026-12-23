"""Naive sliding-window context compaction baseline.

Illustrates two common failure modes observed in ad-hoc agent loops:
1. Dropping the oldest turns verbatim evicts early user constraints, file edits,
   and open error traces without leaving a structured checkpoint.
2. Embedding volatile metadata (such as per-turn timestamps or branch status)
   in the system header invalidates the KV-cache prefix on every turn.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from primitives._common import estimate_tokens, json_dumps_canonical


@dataclass
class NaiveCompactionResult:
    """Serialized prompt parts and summary metadata after naive compaction."""

    system_header: str
    kept_messages: list[dict[str, Any]]
    dropped_count: int
    total_tokens: int
    compacted: bool

    def render_text(self) -> str:
        """Render the full prompt text sent to the model."""
        body = "\n".join(
            f"[{m.get('role', 'unknown')}] {m.get('content', '')}" for m in self.kept_messages
        )
        return f"{self.system_header}\n{body}"

    def to_cache_parts(self) -> tuple[str, str]:
        """Return (static_prefix, dynamic_suffix) for cache prefix accounting."""
        return self.system_header, json_dumps_canonical(self.kept_messages)


class NaiveCompactor:
    """Sliding-window compactor that simply retains the last N messages."""

    def __init__(
        self,
        system_prompt: str,
        token_budget: int = 900,
        keep_last_n: int = 6,
    ) -> None:
        self.system_prompt = system_prompt
        self.token_budget = token_budget
        self.keep_last_n = keep_last_n

    def compact(
        self,
        messages: list[dict[str, Any]],
        turn_metadata: dict[str, str] | None = None,
    ) -> NaiveCompactionResult:
        """Apply naive tail-only sliding-window truncation when over budget."""
        # Anti-pattern: volatile metadata prepended directly inside the system prompt.
        header = self.system_prompt
        if turn_metadata:
            meta_line = " | ".join(f"{k}={v}" for k, v in sorted(turn_metadata.items()))
            header = f"[{meta_line}]\n{self.system_prompt}"

        full_text = header + "\n" + json_dumps_canonical(messages)
        current_tokens = estimate_tokens(full_text)
        if current_tokens <= self.token_budget:
            return NaiveCompactionResult(
                system_header=header,
                kept_messages=list(messages),
                dropped_count=0,
                total_tokens=current_tokens,
                compacted=False,
            )

        kept = list(messages[-self.keep_last_n :]) if self.keep_last_n > 0 else []
        dropped = len(messages) - len(kept)
        compacted_text = header + "\n" + json_dumps_canonical(kept)
        return NaiveCompactionResult(
            system_header=header,
            kept_messages=kept,
            dropped_count=dropped,
            total_tokens=estimate_tokens(compacted_text),
            compacted=True,
        )
