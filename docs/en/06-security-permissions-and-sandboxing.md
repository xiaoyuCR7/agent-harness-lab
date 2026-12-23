English | [简体中文](../zh-CN/06-security-permissions-and-sandboxing.md)

# 06 — Security, Permissions & Sandboxing

## Core Problem & Failure Mode

Untrusted file contents, web pages, and MCP responses can carry **indirect prompt injections** instructing the agent to run destructive commands (`rm -rf`, `git push --force`) or exfiltrate secrets (`printenv | curl ...`). Prompt warnings alone are probabilistic and bypassable.

## Architecture: Defense-in-Depth at the Tool Layer

```text
Model Tool Call
   |
   v
[PreToolUse Policy Gate] (Fail-Closed)
   |-- 1. Path boundary check (resolve symlinks / `..` vs. workspace_root) --> DENY
   |-- 2. Destructive / exfil pattern denylist                              --> DENY
   |-- 3. Safe dev prefix allowlist                                         --> ALLOW
   |-- 4. Unclassified command                                              --> ASK (human gate)
   |
   v
[Execute inside OS / Container / Network Sandbox]
   |
   v
[PostToolUse Output Filter]
   |-- Redact API keys, tokens, credentials -> [REDACTED_SECRET]
   |-- Append immutable AuditEntry (tool, cmd, path, decision, rule, redactions)
```

## Fail-Open vs. Fail-Closed Trade-offs

| Policy | Usability / Prompt Fatigue | Blast Radius on Bypass | Recommended Context |
| :--- | :--- | :--- | :--- |
| Fail-open (default allow) | Minimal prompts | Severe (host/credential loss) | Never for unattended agents |
| Blanket human `ask` | High fatigue (users stop reading) | Medium (approval rubber-stamping) | Short exploratory sessions only |
| Scoped allowlist + fail-closed sandbox | Low fatigue on safe dev loops | Contained to workspace root | Production coding agents |

## Remember Per-Tool Enforcement

As seen in modern CLI architectures, a shell sandbox does **not** automatically guard MCP servers that talk directly to external APIs (email, databases, cloud billing). Every tool family needs its own explicit boundary.

## Reference Primitive

- Runnable comparison: [`primitives/06_permission_sandbox/`](../../primitives/06_permission_sandbox/) (`naive.py` vs. `hardened.py`).

## Practical Checklist

- [ ] Resolve `..` traversal and symlinks before validating workspace path containment.
- [ ] Default unknown commands to `ask` or `deny` rather than silent execution.
- [ ] Redact secrets *before* tool output re-enters model context or trace logs.
- [ ] Keep an append-only audit log recording matched rule IDs for every decision.

---
**Prev:** [← 05 — Control Loops, Retries & Budgets](05-control-loops-retries-and-budgets.md) | **Next:** [07 — Evaluation, Observability & Ops →](07-evaluation-observability-and-ops.md)
