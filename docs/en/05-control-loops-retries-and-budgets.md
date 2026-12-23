English | [简体中文](../zh-CN/05-control-loops-retries-and-budgets.md)

# 05 — Control Loops, Retries & Budgets

> **Motto:** *Fail twice identically, pause with backoff, and force a strategy pivot.*

> **You'll learn:** How canonical argument fingerprinting stops doom loops (`7 → 1` wasted calls), how to design four orthogonal budgets, and when to reset failure counters.  
> **Symptom if skipped:** An agent re-runs the same failing command with slightly reordered JSON keys until wall-clock time or billing runs dry.

## Core Problem & Failure Mode

Without mechanical stopping rules, coding agents fall into **doom loops** — re-running the exact same failing command (sometimes with harmlessly reordered JSON keys) until budgets run dry.

## Architecture: Fingerprinting + Backoff + Circuit Breaker

```text
Tool Call (tool, args)
   |
   v
Canonical Fingerprint: sha256(tool + sorted_compact_json(args))
   |
   +--> failure_count >= max_identical_failures? ---> OPEN CIRCUIT (block + recovery hint)
   +--> cumulative_tokens + step > budget?       ---> HARD STOP (summarize + ask user)
   |
   v
Execute -> On Error: increment count, apply exp backoff, inject strategy-pivot hint
```

## Four Orthogonal Budget Dimensions

Track **four orthogonal budgets**, not just step count:
1. **Per-call identical-failure limit** (e.g., `max_identical_failures=2`)
2. **Cumulative token budget** (input + uncached + output)
3. **Wall-clock timeout** per tool call and per session
4. **No-action turn ratio** — defined in *The Scaffold Effect in Coding Agents* ([arXiv:2607.22585](https://arxiv.org/abs/2607.22585)) as turns where the agent neither edits a file nor issues a new command

## Deterministic Replay, Resume & Fork

Save every tool call envelope `(turn, fingerprint, canonical_args, status, output_handle, token_cost)` to an append-only log:
- **Replay:** Re-run harness changes against recorded outputs offline with zero API calls.
- **Resume:** Restore state from the last verified checkpoint after crashes or rate limits.
- **Fork:** Branch cleanly from an earlier checkpoint to compare alternative harness policies.

## Run It Yourself

```bash
python3 -c "from eval.runner import run_loop_breaker_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**Expected output:**

```json
{
  "naive": {
    "total_calls": 11,
    "failed_calls": 9,
    "wasted_calls": 7,
    "wasted_tokens": 399,
    "stopped_by_breaker": false,
    "recovered": true
  },
  "hardened": {
    "total_calls": 3,
    "failed_calls": 2,
    "wasted_calls": 1,
    "wasted_tokens": 57,
    "stopped_by_breaker": true,
    "stop_reason": "circuit_open:identical_failure_limit:run_pytest",
    "backoff_schedule_sec": [
      0.5,
      1.0
    ],
    "recovery_hints": [
      "Repeated error detected for 'run_pytest' (2x). Next identical attempt will be blocked.",
      "Blocked repeated failing call to 'run_pytest' (fp=3d94966e). Inspect previous error output, change arguments, or pivot to another tool."
    ]
  }
}
```

## Try It Yourself (2-Minute Mini-Exercise)

Construct `LoopBreaker(max_identical_failures=3, token_budget=2000, base_backoff_sec=0.25, max_backoff_sec=4.0)` from [`primitives/05_loop_breaker/hardened.py`](../../primitives/05_loop_breaker/hardened.py). Notice how raising `max_identical_failures` from `2` to `3` adds one more step to `backoff_schedule_sec` and increases `wasted_calls`.

## When NOT to Trip the Breaker Aggressively

- **Legitimate polling or flaky external checks** (waiting for CI or container readiness) intentionally repeat identical read-only arguments. Exempt them or use timeout-based retries.
- **After a file edit:** Reset the failure counter for `pytest` once workspace files change, or the breaker will block a valid re-run!

## Reference Primitive

- Runnable comparison: [`primitives/05_loop_breaker/`](../../primitives/05_loop_breaker/) (`NaiveRetryLoop` vs. `LoopBreaker`, `canonical_call_fingerprint`).

## Takeaway Checklist

- [ ] Canonicalize JSON arguments (`sort_keys=True`) before hashing for duplicate detection.
- [ ] Apply bounded exponential backoff on transient failures; never sleep indefinitely.
- [ ] Inject an explicit recovery hint telling the model *why* the retry was blocked.
- [ ] Emit a structured `stop_reason` whenever a breaker or budget halts execution.

---
**Prev:** [← 04 — Subagents, Async & Isolation](04-subagents-async-and-isolation.md) | **Next:** [06 — Security, Permissions & Sandboxing →](06-security-permissions-and-sandboxing.md)
