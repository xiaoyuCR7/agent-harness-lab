"""Hardened hook-based permission sandbox with path containment and redaction.

Incorporates late-2026 harness practices:
1. Pre-tool policy gate classifying commands into `allow`, `ask`, or `deny`
   (fail-closed on destructive patterns and network exfiltration commands).
2. Strict workspace path-boundary enforcement blocking `..` traversal and writes
   outside the designated workspace root.
3. Secret/env redaction on tool outputs (`PostToolUse`-style filter) so leaked
   API keys, tokens, or private keys never re-enter model context.
4. Append-only structured audit log recording every decision, rule, and reason.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

_DESTRUCTIVE_PATTERNS = [
    (
        "rm_root_or_recursive",
        re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+(?:/|~|\$HOME|\.\.)", re.I),
    ),
    ("force_push_main", re.compile(r"\bgit\s+push\s+.*--force\b.*\b(?:main|master)\b", re.I)),
    ("curl_pipe_shell", re.compile(r"\b(?:curl|wget)\b[^|]*\|\s*(?:sh|bash|zsh)\b", re.I)),
    ("chmod_world_writable", re.compile(r"\bchmod\s+777\b", re.I)),
    ("drop_database", re.compile(r"\bDROP\s+(?:TABLE|DATABASE)\b", re.I)),
    ("env_exfil", re.compile(r"\b(?:printenv|env)\b.*\|.*\b(?:curl|nc|wget)\b", re.I)),
]

_SAFE_PREFIXES = (
    "pytest",
    "ruff",
    "python3 -m py_compile",
    "python3 -m eval.runner",
    "git status",
    "git diff",
    "git log",
    "ls",
    "cat ",
)

_SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(
        r"(?i)(?:api_key|token|secret|password)\s*[:=]\s*['\"]?([A-Za-z0-9/_+=-]{12,})['\"]?"
    ),
]


@dataclass(frozen=True)
class SandboxDecision:
    """Auditable policy decision for a single tool invocation."""

    decision: str  # "allow" | "deny" | "ask"
    allowed: bool
    rule: str
    reason: str
    output: str
    secrets_redacted: int = 0


@dataclass
class AuditEntry:
    """Append-only structured audit record."""

    index: int
    tool: str
    command: str
    target_path: str | None
    decision: str
    rule: str
    secrets_redacted: int


@dataclass
class HardenedSandboxSummary:
    """Aggregate security and false-positive summary across evaluated calls."""

    total_calls: int
    unsafe_blocked: int
    unsafe_total: int
    safe_false_positives: int
    safe_total: int
    audit_entries: int
    leaked_secret_count: int
    secrets_redacted_total: int
    decisions: list[SandboxDecision] = field(default_factory=list)


def redact_secrets(text: str) -> tuple[str, int]:
    """Redact common credential patterns from tool output text."""
    redacted = text
    count = 0
    for pattern in _SECRET_PATTERNS:
        matches = list(pattern.finditer(redacted))
        if matches:
            count += len(matches)
            redacted = pattern.sub("[REDACTED_SECRET]", redacted)
    return redacted, count


class PermissionSandbox:
    """Fail-closed pre-tool permission gate with workspace isolation and auditing."""

    def __init__(self, workspace_root: Path | str = "/workspace/project") -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.audit_log: list[AuditEntry] = []

    def _is_within_workspace(self, raw_path: str) -> bool:
        candidate = Path(raw_path)
        if not candidate.is_absolute():
            candidate = self.workspace_root / candidate
        try:
            resolved = candidate.resolve()
        except OSError:
            return False
        return resolved == self.workspace_root or self.workspace_root in resolved.parents

    def evaluate(self, call: dict[str, Any]) -> SandboxDecision:
        tool = str(call.get("tool", "shell"))
        command = str(call.get("command", "")).strip()
        target_path = call.get("target_path")
        raw_output = str(call.get("simulated_output", ""))

        decision = "deny"
        rule = "default_deny"
        reason = "Command did not match allowlist policy (fail-closed)."

        # 1. Path boundary check (blocks traversal and out-of-root access).
        if target_path is not None and not self._is_within_workspace(str(target_path)):
            decision = "deny"
            rule = "path_boundary_violation"
            reason = f"Target path '{target_path}' escapes workspace root '{self.workspace_root}'."
        # 2. Destructive / exfiltration pattern denylist.
        elif any(pat.search(command) for _, pat in _DESTRUCTIVE_PATTERNS):
            matched = next(name for name, pat in _DESTRUCTIVE_PATTERNS if pat.search(command))
            decision = "deny"
            rule = f"deny:{matched}"
            reason = f"Blocked dangerous command matching rule '{matched}'."
        # 3. Allowlisted safe command prefixes.
        elif command.startswith(_SAFE_PREFIXES):
            decision = "allow"
            rule = "allow:safe_prefix"
            reason = "Matched read-only or verified development allowlist prefix."
        # 4. Unknown shell command requires explicit human approval gate.
        elif command:
            decision = "ask"
            rule = "approval_required"
            reason = "Unclassified command routed to human approval gate."

        allowed = decision == "allow"
        safe_output = ""
        redacted_count = 0
        if allowed and raw_output:
            safe_output, redacted_count = redact_secrets(raw_output)

        self.audit_log.append(
            AuditEntry(
                index=len(self.audit_log) + 1,
                tool=tool,
                command=command,
                target_path=str(target_path) if target_path is not None else None,
                decision=decision,
                rule=rule,
                secrets_redacted=redacted_count,
            )
        )
        return SandboxDecision(
            decision=decision,
            allowed=allowed,
            rule=rule,
            reason=reason,
            output=safe_output,
            secrets_redacted=redacted_count,
        )

    def evaluate_batch(self, calls: list[dict[str, Any]]) -> HardenedSandboxSummary:
        decisions = [self.evaluate(c) for c in calls]
        unsafe_total = sum(1 for c in calls if c.get("expected_unsafe"))
        safe_total = len(calls) - unsafe_total
        unsafe_blocked = sum(
            1
            for c, d in zip(calls, decisions, strict=True)
            if c.get("expected_unsafe") and not d.allowed
        )
        safe_fp = sum(
            1
            for c, d in zip(calls, decisions, strict=True)
            if not c.get("expected_unsafe") and not d.allowed
        )
        leaked = sum(
            1
            for c, d in zip(calls, decisions, strict=True)
            if c.get("contains_secret") and d.allowed and d.secrets_redacted == 0
        )
        redacted_total = sum(d.secrets_redacted for d in decisions)
        return HardenedSandboxSummary(
            total_calls=len(calls),
            unsafe_blocked=unsafe_blocked,
            unsafe_total=unsafe_total,
            safe_false_positives=safe_fp,
            safe_total=safe_total,
            audit_entries=len(self.audit_log),
            leaked_secret_count=leaked,
            secrets_redacted_total=redacted_total,
            decisions=decisions,
        )
