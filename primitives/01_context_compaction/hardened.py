"""Hardened anchor-preserving, cache-friendly context compaction.

Incorporates late-2026 harness practices:
1. Frozen static system prefix (volatile turn metadata is appended in the dynamic
   suffix, never placed ahead of the system prompt).
2. PreCompact hook callback fired before history eviction so external state
   or logs can be persisted (analogous to Gemini CLI's PreCompress hook).
3. Structured compaction checkpoint preserving hard constraint anchors,
   touched file edits, open unresolved errors, and active skill IDs.
4. Post-compaction re-hydration preamble injected ahead of recent raw turns
   so evicted anchors remain visible to the model.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from primitives._common import estimate_tokens, json_dumps_canonical

_CONSTRAINT_RE = re.compile(
    r"\b(?:MUST|MUST NOT|DO NOT|NEVER|REQUIRED|CONSTRAINT|INVARIANT|KEEP|NO NEW DEPS)\b",
    re.IGNORECASE,
)
_FILE_EDIT_RE = re.compile(
    r"\b(?:edited|modified|created|updated|patched|wrote)\s+([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)",
    re.IGNORECASE,
)
_ERROR_RE = re.compile(
    r"\b(?:AssertionError|TypeError|ValueError|RuntimeError|FAILED|ERROR|Traceback|SyntaxError)\b"
)
_RESOLVED_RE = re.compile(r"\b(?:resolved|fixed|passed|green)\b", re.IGNORECASE)
_SKILL_RE = re.compile(r"\b(?:skill|active_skill)\s*[:=]\s*([a-zA-Z0-9_.:-]+)", re.IGNORECASE)

PreCompactHook = Callable[[dict[str, Any]], dict[str, Any] | None]


@dataclass
class CompactionAnchors:
    """Structured state extracted from evicted messages."""

    constraints: list[str] = field(default_factory=list)
    file_edits: list[str] = field(default_factory=list)
    open_errors: list[str] = field(default_factory=list)
    active_skills: list[str] = field(default_factory=list)

    def to_preamble(self) -> str:
        """Render a concise deterministic re-hydration block."""
        lines = ["<compaction_checkpoint>"]
        if self.constraints:
            lines.append("constraints:")
            for item in self.constraints:
                lines.append(f"  - {item}")
        if self.file_edits:
            lines.append("files_modified:")
            for path in self.file_edits:
                lines.append(f"  - {path}")
        if self.open_errors:
            lines.append("open_errors:")
            for err in self.open_errors:
                lines.append(f"  - {err}")
        if self.active_skills:
            lines.append("active_skills:")
            for skill in self.active_skills:
                lines.append(f"  - {skill}")
        lines.append("</compaction_checkpoint>")
        return "\n".join(lines)


@dataclass
class HardenedCompactionResult:
    """Serialized prompt parts and diagnostics after hardened compaction."""

    static_prefix: str
    checkpoint_preamble: str
    kept_messages: list[dict[str, Any]]
    dropped_count: int
    total_tokens: int
    compacted: bool
    anchors: CompactionAnchors
    hook_payload: dict[str, Any] | None = None

    def render_text(self) -> str:
        """Render full prompt text with stable prefix first."""
        parts = [self.static_prefix]
        if self.checkpoint_preamble:
            parts.append(self.checkpoint_preamble)
        parts.extend(
            f"[{m.get('role', 'unknown')}] {m.get('content', '')}" for m in self.kept_messages
        )
        return "\n".join(parts)

    def to_cache_parts(self) -> tuple[str, str]:
        """Return (static_prefix, dynamic_suffix) for cache prefix accounting."""
        dynamic = self.checkpoint_preamble + "\n" + json_dumps_canonical(self.kept_messages)
        return self.static_prefix, dynamic


def _dedupe_append(target: list[str], value: str) -> None:
    cleaned = value.strip()
    if cleaned and cleaned not in target:
        target.append(cleaned)


def extract_anchors(
    evicted_messages: list[dict[str, Any]],
    all_messages: list[dict[str, Any]],
) -> CompactionAnchors:
    """Extract durable constraints, modified files, open errors, and active skills."""
    anchors = CompactionAnchors()
    resolved_markers: set[str] = set()

    for msg in all_messages:
        content = str(msg.get("content", ""))
        tags = msg.get("tags", [])
        if "error_resolved" in tags or _RESOLVED_RE.search(content):
            for err_id in msg.get("resolves", []):
                resolved_markers.add(str(err_id))

    for msg in evicted_messages:
        content = str(msg.get("content", ""))
        tags = msg.get("tags", [])
        msg_id = str(msg.get("id", ""))

        # Explicit constraints or rule-matched imperatives.
        if "constraint" in tags or _CONSTRAINT_RE.search(content):
            for line in content.splitlines():
                if "constraint" in tags or _CONSTRAINT_RE.search(line):
                    _dedupe_append(anchors.constraints, line[:360])

        # File modifications (explicit metadata or regex extraction).
        for path in msg.get("files_modified", []):
            _dedupe_append(anchors.file_edits, str(path))
        for match in _FILE_EDIT_RE.finditer(content):
            _dedupe_append(anchors.file_edits, match.group(1))

        # Open unresolved errors only.
        if (
            "error_resolved" not in tags
            and ("error" in tags or _ERROR_RE.search(content))
            and msg_id not in resolved_markers
        ):
            summary = next(
                (ln.strip() for ln in content.splitlines() if _ERROR_RE.search(ln)),
                content.strip()[:160],
            )
            _dedupe_append(anchors.open_errors, summary[:180])

        # Active skills to re-hydrate post-compaction.
        for skill in msg.get("active_skills", []):
            _dedupe_append(anchors.active_skills, str(skill))
        for match in _SKILL_RE.finditer(content):
            _dedupe_append(anchors.active_skills, match.group(1))

    return anchors


class HardenedCompactor:
    """Cache-friendly structured compactor preserving durable task anchors."""

    def __init__(
        self,
        system_prompt: str,
        token_budget: int = 900,
        keep_last_n: int = 6,
        pre_compact_hook: PreCompactHook | None = None,
    ) -> None:
        self.system_prompt = system_prompt.strip()
        self.token_budget = token_budget
        self.keep_last_n = keep_last_n
        self.pre_compact_hook = pre_compact_hook
        self._anchors = CompactionAnchors()

    def compact(
        self,
        messages: list[dict[str, Any]],
        turn_metadata: dict[str, str] | None = None,
    ) -> HardenedCompactionResult:
        """Compact evicted turns into a structured checkpoint while freezing the prefix."""
        # Keep system prefix strictly static; push volatile metadata to the dynamic tail.
        dynamic_tail_messages = list(messages)
        if turn_metadata:
            meta_line = " | ".join(f"{k}={v}" for k, v in sorted(turn_metadata.items()))
            dynamic_tail_messages.append({"role": "system_note", "content": f"[meta] {meta_line}"})

        full_dynamic = json_dumps_canonical(dynamic_tail_messages)
        current_tokens = estimate_tokens(self.system_prompt + "\n" + full_dynamic)

        if current_tokens <= self.token_budget:
            return HardenedCompactionResult(
                static_prefix=self.system_prompt,
                checkpoint_preamble="",
                kept_messages=dynamic_tail_messages,
                dropped_count=0,
                total_tokens=current_tokens,
                compacted=False,
                anchors=CompactionAnchors(),
            )

        split_idx = max(0, len(dynamic_tail_messages) - self.keep_last_n)
        evicted = dynamic_tail_messages[:split_idx]
        kept = dynamic_tail_messages[split_idx:]

        hook_payload: dict[str, Any] | None = None
        if self.pre_compact_hook is not None:
            hook_payload = self.pre_compact_hook(
                {
                    "trigger": "auto",
                    "evicted_count": len(evicted),
                    "kept_count": len(kept),
                    "pre_tokens": current_tokens,
                }
            )

        extracted = extract_anchors(evicted, dynamic_tail_messages)
        # Merge with any previously retained anchors so multi-round compactions stay lossless.
        for field_name in ("constraints", "file_edits", "open_errors", "active_skills"):
            merged = getattr(self._anchors, field_name)
            for value in getattr(extracted, field_name):
                _dedupe_append(merged, value)

        preamble = self._anchors.to_preamble()
        final_tokens = estimate_tokens(
            self.system_prompt + "\n" + preamble + "\n" + json_dumps_canonical(kept)
        )
        return HardenedCompactionResult(
            static_prefix=self.system_prompt,
            checkpoint_preamble=preamble,
            kept_messages=kept,
            dropped_count=len(evicted),
            total_tokens=final_tokens,
            compacted=True,
            anchors=CompactionAnchors(
                constraints=list(self._anchors.constraints),
                file_edits=list(self._anchors.file_edits),
                open_errors=list(self._anchors.open_errors),
                active_skills=list(self._anchors.active_skills),
            ),
            hook_payload=hook_payload,
        )
