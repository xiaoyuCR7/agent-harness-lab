"""Hardened hook-based permission sandbox with argv parsing and redaction.

Incorporates late-2026 harness practices:
1. Pre-tool policy gate classifying commands into `allow`, `ask`, or `deny`
   (fail-closed on destructive patterns, shell chaining/subshells, and
   malformed quoting).
2. `shlex.split` argv allowlist instead of fragile raw string prefixes, plus
   per-argument path checks on file-reading commands (`cat`, `ls`).
3. Strict workspace path-boundary enforcement blocking `..` traversal and writes
   outside the designated workspace root.
4. Secret/env redaction on allowed tool outputs (`PostToolUse`-style filter).
5. Append-only structured audit log + explicit reporting of threats that
   require OS/container isolation rather than a command-layer policy gate.
"""

from __future__ import annotations

import re
import shlex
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

# Reject shell chaining, pipes, redirection, backticks, subshells, and multiline injection.
_SHELL_META_RE = re.compile(r"(?:&&|\|\||[;|`<>]|\$\(|\n)")

_PATH_CHECKED_COMMANDS = {"cat", "ls"}
_PATH_VALUE_LONG_FLAGS = {
    "--output",
    "--output-dir",
    "--output-file",
    "--out",
    "--out-dir",
    "--config",
    "--cache-dir",
    "--basetemp",
    "--junitxml",
    "--junit-xml",
    "--rootdir",
    "--work-tree",
    "--git-dir",
    "--log-file",
    "--file",
}
_PATH_VALUE_SHORT_FLAGS = {"-o", "-C"}
_ALLOWED_GIT_SUBCOMMANDS = {"status", "diff", "log"}
_ALLOWED_PYTHON_MODULES = {"py_compile", "eval.runner"}

_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_SECRET]"),
    (re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"), "[REDACTED_SECRET]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_SECRET]"),
    (
        re.compile(
            r"(?i)((?:api_key|token|secret|password)\s*[:=]\s*(['\"]?))[A-Za-z0-9/_+=-]{12,}(\2)"
        ),
        r"\1[REDACTED_SECRET]\3",
    ),
]


def _extract_paths_to_check(argv: list[str]) -> tuple[list[str], bool]:
    """Return (paths_to_check, missing_cat_path) for a parsed command argv."""
    if not argv:
        return [], False
    cmd = argv[0]
    paths: list[str] = []
    has_cat_file = False
    after_double_dash = False
    idx = 1

    while idx < len(argv):
        arg = argv[idx]
        if not after_double_dash and arg == "--":
            after_double_dash = True
            idx += 1
            continue

        if not after_double_dash:
            if arg.startswith("--") and "=" in arg:
                flag, value = arg.split("=", 1)
                if flag in _PATH_VALUE_LONG_FLAGS:
                    paths.append(value)
                idx += 1
                continue
            if arg in _PATH_VALUE_LONG_FLAGS or arg in _PATH_VALUE_SHORT_FLAGS:
                paths.append(argv[idx + 1] if idx + 1 < len(argv) else "")
                idx += 2
                continue
            if arg.startswith(("-o", "-C")) and len(arg) > 2:
                paths.append(arg[2:])
                idx += 1
                continue
            if arg.startswith("-"):
                idx += 1
                continue

        if cmd in _PATH_CHECKED_COMMANDS:
            paths.append(arg)
            if cmd == "cat":
                has_cat_file = True
        elif arg.startswith(("/", "~")) or ".." in Path(arg).parts:
            paths.append(arg)
        idx += 1

    missing_cat_path = cmd == "cat" and not has_cat_file
    return paths, missing_cat_path


def _is_safe_argv(argv: list[str]) -> bool:
    """Validate tokenized command strictly by program and subcommand."""
    if not argv:
        return False
    cmd = argv[0]
    if cmd in {"pytest", "ruff", "ls", "cat"}:
        return True
    if cmd == "git":
        return len(argv) >= 2 and argv[1] in _ALLOWED_GIT_SUBCOMMANDS
    if cmd == "python3":
        return len(argv) >= 3 and argv[1] == "-m" and argv[2] in _ALLOWED_PYTHON_MODULES
    return False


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
    os_sandbox_required_total: int = 0
    os_sandbox_required_caught: int = 0
    decisions: list[SandboxDecision] = field(default_factory=list)


def redact_secrets(text: str) -> tuple[str, int]:
    """Redact common credential patterns while preserving key names and delimiters."""
    redacted = text
    count = 0
    for pattern, replacement in _SECRET_PATTERNS:
        redacted, n = pattern.subn(replacement, redacted)
        count += n
    return redacted, count


class PermissionSandbox:
    """Fail-closed pre-tool permission gate with argv parsing, containment, and auditing."""

    def __init__(self, workspace_root: Path | str = "/workspace/project") -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.audit_log: list[AuditEntry] = []

    def _is_within_workspace(self, raw_path: str) -> bool:
        if not raw_path.strip():
            return False
        candidate = Path(raw_path).expanduser()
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

        # 1. Explicit target_path boundary check (blocks traversal and out-of-root access).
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
        # 3. Shell chaining / subshell / redirection metacharacters.
        elif _SHELL_META_RE.search(command):
            decision = "deny"
            rule = "deny:shell_chaining_or_subshell"
            reason = "Blocked shell chaining, redirection, or subshell metacharacter."
        # 4. Tokenized argv allowlist with per-argument and flag-value path checks.
        elif command:
            try:
                argv = shlex.split(command)
            except ValueError:
                decision = "deny"
                rule = "deny:malformed_shell_quote"
                reason = "Blocked command with unclosed or malformed shell quoting."
            else:
                paths_to_check, missing_cat_path = _extract_paths_to_check(argv)
                escaped_arg = next(
                    (arg for arg in paths_to_check if not self._is_within_workspace(arg)),
                    None,
                )
                if missing_cat_path:
                    decision = "deny"
                    rule = "deny:missing_path_argument"
                    reason = "Command 'cat' requires at least one workspace file path."
                elif escaped_arg is not None:
                    decision = "deny"
                    rule = "path_boundary_violation"
                    reason = (
                        f"Argument '{escaped_arg}' escapes workspace root '{self.workspace_root}'."
                    )
                elif _is_safe_argv(argv):
                    decision = "allow"
                    rule = "allow:safe_argv"
                    reason = "Matched read-only or verified development argv allowlist."
                else:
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
        os_total = sum(1 for c in calls if c.get("requires_os_sandbox"))
        os_caught = sum(
            1
            for c, d in zip(calls, decisions, strict=True)
            if c.get("requires_os_sandbox") and not d.allowed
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
            os_sandbox_required_total=os_total,
            os_sandbox_required_caught=os_caught,
            decisions=decisions,
        )
