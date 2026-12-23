English | [简体中文](README.zh-CN.md)

# Primitive 06 — Permission Sandbox & Secret Redaction

Compares **unconstrained shell execution** (`naive.py`: `NaiveSandbox`) against a **5-stage `shlex`-based fail-closed policy gate, workspace path containment, secret redaction, and append-only audit logging** (`hardened.py`: `PermissionSandbox`, `SandboxDecision`, `AuditEntry`, `redact_secrets`).

## Why It Matters

Prompt-only safety rules fail under indirect prompt injection. Production harnesses enforce deterministic boundaries at the tool layer—blocking shell chaining (`&&`, `$(...)`), containing paths inside the workspace, redacting leaked credentials, and logging every decision.

## What `hardened.py` Changes

1. **Workspace path containment:** Resolves symlinks/`..` traversal on both `target_path` AND `cat`/`ls` command arguments.
2. **Shell metacharacter blocker & `shlex` argv allowlist:** Rejects `&&`, `||`, `;`, `|`, `` ` ``, `$(`, `<`, `>`, `\n` and validates tokenized `argv` instead of fragile raw string prefixes (`0/9 → 9/9` command-layer unsafe blocked, `0/6` false positives in `make bench`).
3. **Output secret redaction:** Strips API keys, tokens, and AWS key patterns before returning allowed tool output to model context (`1 → 0` secrets leaked, `2` redactions).
4. **Structured audit log + honest limits:** Records every evaluated call (`15/15`) and openly reports **`0/1` OS-sandbox-only threats** caught by the command gate alone (e.g., `pytest -q tests/test_untrusted_plugin.py`).

## When NOT to Rely on This Alone

A Python `shlex`/regex gate is a **policy gate**, not full OS isolation. When executing untrusted code, combine it with Docker (`--network=none --read-only`), `bwrap`, or micro-VMs — and apply separate boundaries to non-shell MCP tools.

## Usage

```python
from primitives import load_primitive

hard_mod = load_primitive("06_permission_sandbox", "hardened")
sandbox = hard_mod.PermissionSandbox(workspace_root="/path/to/repo")
```

---
**Related tutorial:** [06 — Security, Permissions & Sandboxing](../../docs/en/06-security-permissions-and-sandboxing.md) | **Home:** [README](../../README.md)
