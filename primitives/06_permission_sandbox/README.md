English | [简体中文](README.zh-CN.md)

# Primitive 06 — Permission Sandbox & Secret Redaction

Compares **unconstrained shell execution** (`naive.py`: `NaiveSandbox`) against **fail-closed pre-tool policy gates, workspace path containment, secret redaction, and append-only audit logging** (`hardened.py`: `PermissionSandbox`, `SandboxDecision`, `AuditEntry`, `redact_secrets`).

## Why It Matters

Prompt-only safety rules fail under indirect prompt injection. Production harnesses enforce deterministic boundaries at the tool layer—blocking destructive commands, containing file writes inside the workspace, redacting leaked credentials from tool output, and logging every decision.

## What `hardened.py` Changes

1. **Workspace path containment:** Resolves symlinks/`..` traversal and denies targets escaping `workspace_root`.
2. **Allowlist / denylist classifier:** Denies destructive and exfiltration patterns immediately; allows verified dev prefixes; routes unknown commands to an `ask` approval gate (`0/7 → 7/7` unsafe blocked, `0/5` false positives in `make bench`).
3. **Output secret redaction:** Strips API keys, tokens, and AWS key patterns before returning tool output to model context (`1 → 0` secrets leaked).
4. **Structured audit log:** Records every evaluated call with decision, matched rule, and redaction count (`12/12`).

## When NOT to Rely on This Alone

A Python prefix/regex classifier is a **policy gate**, not full OS isolation. When executing untrusted code, combine it with containers, micro-VMs, or OS sandboxes — and apply separate boundaries to non-shell MCP tools.

## Usage

```python
from primitives import load_primitive

hard_mod = load_primitive("06_permission_sandbox", "hardened")
sandbox = hard_mod.PermissionSandbox(workspace_root="/path/to/repo")
```

---
**Related tutorial:** [06 — Security, Permissions & Sandboxing](../../docs/en/06-security-permissions-and-sandboxing.md) | **Home:** [README](../../README.md)
