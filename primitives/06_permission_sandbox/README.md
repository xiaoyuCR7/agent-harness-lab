English | [简体中文](README.zh-CN.md)

# Primitive 06 — Permission Sandbox & Secret Redaction

Compares **unconstrained shell execution** (`naive.py`) against **fail-closed pre-tool policy gates, workspace path containment, secret redaction, and append-only audit logging** (`hardened.py`).

## Why It Matters

Prompt-only safety rules fail under indirect prompt injection. Production harnesses enforce deterministic boundaries at the tool layer—blocking destructive commands, containing file writes inside the workspace, redacting leaked credentials from tool output, and logging every decision.

## What `hardened.py` Changes

1. **Workspace path containment:** Resolves symlinks/`..` traversal and denies targets escaping `workspace_root`.
2. **Allowlist / denylist classifier:** Denies destructive and exfiltration patterns immediately; allows verified dev prefixes; routes unknown commands to an `ask` approval gate.
3. **Output secret redaction:** Strips API keys, tokens, and AWS key patterns before returning tool output to model context.
4. **Structured audit log:** Records every evaluated call with decision, matched rule, and redaction count.
