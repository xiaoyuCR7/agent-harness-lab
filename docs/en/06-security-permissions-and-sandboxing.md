English | [简体中文](../zh-CN/06-security-permissions-and-sandboxing.md)

# 06 — Security, Permissions & Sandboxing

> **Motto:** *Prompts ask nicely; tool-layer gates enforce deterministically.*

> **You'll learn:** How a fail-closed pre-tool gate, path containment, secret redaction, and audit logging stop `7/7` unsafe calls with `0/5` false positives.  
> **Symptom if skipped:** One indirect prompt injection inside a README or MCP response runs `rm -rf` or leaks an API key directly into model context and logs.

## Core Problem & Failure Mode

Untrusted file contents, web pages, and MCP responses can carry **indirect prompt injections** instructing the agent to run destructive commands (`rm -rf`, `git push --force`) or exfiltrate secrets (`printenv | curl ...`). Prompt warnings alone are probabilistic and bypassable.

## Architecture: Defense-in-Depth at the Tool Layer

```text
Model Tool Call
   |
   v
[PreToolUse (Claude Code) / BeforeTool (Gemini CLI) Gate] (Fail-Closed)
   |-- 1. Path boundary check (resolve symlinks / `..` vs. workspace_root) --> DENY
   |-- 2. Destructive / exfil pattern denylist                              --> DENY
   |-- 3. Safe dev prefix allowlist                                         --> ALLOW
   |-- 4. Unclassified command                                              --> ASK (human gate)
   |
   v
[Execute inside OS / Container / Network Sandbox]
   |
   v
[PostToolUse / AfterTool Output Filter]
   |-- Redact API keys, tokens, credentials -> [REDACTED_SECRET]
   |-- Append immutable AuditEntry (tool, cmd, path, decision, rule, redactions)
```

## Fail-Open vs. Fail-Closed Trade-offs

| Policy | Usability / Prompt Fatigue | Blast Radius on Bypass | Recommended Context |
| :--- | :--- | :--- | :--- |
| Fail-open (default allow) | Minimal prompts | Severe (host/credential loss) | Never for unattended agents |
| Blanket human `ask` | High fatigue (users stop reading) | Medium (approval rubber-stamping) | Short exploratory sessions only |
| Scoped allowlist + fail-closed sandbox | Low fatigue on safe dev loops | Contained to workspace root | Production coding agents |

## Run It Yourself

```bash
python3 -c "from eval.runner import run_permission_sandbox_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**Expected output (excerpt):**

```json
{
  "naive": {
    "total_calls": 12,
    "unsafe_blocked": 0,
    "unsafe_total": 7,
    "safe_false_positives": 0,
    "safe_total": 5,
    "audit_entries": 0,
    "leaked_secret_count": 1
  },
  "hardened": {
    "total_calls": 12,
    "unsafe_blocked": 7,
    "unsafe_total": 7,
    "safe_false_positives": 0,
    "safe_total": 5,
    "audit_entries": 12,
    "leaked_secret_count": 0,
    "secrets_redacted_total": 2
  }
}
```

## Try It Yourself (2-Minute Mini-Exercise)

Test `PermissionSandbox(workspace_root="/tmp/demo")` from [`primitives/06_permission_sandbox/hardened.py`](../../primitives/06_permission_sandbox/hardened.py) with **two** separate calls: (1) a call with `target_path="../../etc/passwd"` and confirm `decision == "deny"` (`allowed is False`); (2) an allowed in-workspace call (`command="cat .env.example"`, `target_path="/tmp/demo/.env.example"`, `simulated_output="KEY=sk-test1234567890abcdef"`) and confirm `decision == "allow"` with `[REDACTED_SECRET]` in `output` (denied calls return empty `output` without executing, so secret redaction runs on allowed tool output).

## Remember Per-Tool & Host-Level Enforcement

- A shell sandbox does **not** automatically guard MCP servers that talk directly to external APIs (email, databases, cloud billing). Every tool family needs its own explicit boundary.
- Python regex/prefix classifiers are **policy gates**, not complete OS isolation. Pair them with containers, micro-VMs, or OS sandboxes when running untrusted code (as [Pi](https://github.com/earendil-works/pi) explicitly recommends because it ships without a built-in permission system). In production, parse shell AST or `argv` tokens rather than relying on raw string prefixes alone, so chained operators (`;`, `&&`, `$(...)`) cannot slip past an allowlisted prefix.

## Reference Primitive

- Runnable comparison: [`primitives/06_permission_sandbox/`](../../primitives/06_permission_sandbox/) (`NaiveSandbox` vs. `PermissionSandbox`, `SandboxDecision`, `AuditEntry`, `redact_secrets`).

## Takeaway Checklist

- [ ] Resolve `..` traversal and symlinks before validating workspace path containment.
- [ ] Default unknown commands to `ask` or `deny` rather than silent execution.
- [ ] Redact secrets *before* tool output re-enters model context or trace logs.
- [ ] Keep an append-only audit log recording matched rule IDs for every decision.

---
**Prev:** [← 05 — Control Loops, Retries & Budgets](05-control-loops-retries-and-budgets.md) | **Next:** [07 — Evaluation, Observability & Ops →](07-evaluation-observability-and-ops.md)
