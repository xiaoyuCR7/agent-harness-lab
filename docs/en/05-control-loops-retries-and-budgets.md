English | [简体中文](../zh-CN/05-control-loops-retries-and-budgets.md)

# 05 — Control Loops, Retries & Budgets

## Core Problem & Failure Mode

Without mechanical stopping rules, coding agents fall into **doom loops**—re-running the exact same failing command (sometimes with harmlessly reordered JSON keys) until wall-clock time or billing budgets run dry.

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

In our offline benchmark (`05_loop_breaker`), canonical fingerprinting cuts wasted duplicate calls from `7` to `1` (`-85.7%`) and wasted tokens from `399` to `57` (`-85.7%`), stopping at call `3` with `stop_reason: circuit_open:identical_failure_limit:run_pytest`, backoff schedule `[0.5, 1.0]`, and `2` recovery hints.

## Four Orthogonal Budget Dimensions

Track **four orthogonal budgets**, not just step count:
1. **Per-call identical-failure limit** (e.g., `max_identical_failures=2`)
2. **Cumulative token budget** (input + uncached + output)
3. **Wall-clock timeout** per tool call and per session
4. **No-action turn ratio** — defined in *The Scaffold Effect in Coding Agents* ([arXiv:2607.22585](https://arxiv.org/abs/2607.22585)) as turns where the agent neither edits a file nor issues a new command (an oversight-tax proxy)

## Deterministic Replay, Resume & Fork

Save every tool call envelope `(turn, fingerprint, canonical_args, status, output_handle, token_cost)` to an append-only log:
- **Replay:** Re-run harness changes against recorded outputs offline with zero API calls.
- **Resume:** Restore state from the last verified checkpoint after crashes or rate limits.
- **Fork:** Branch cleanly from an earlier checkpoint to compare alternative harness policies.

## When NOT to Trip the Breaker Aggressively

- **Legitimate polling or flaky external checks** (e.g., waiting for a CI job or container readiness probe) intentionally repeat identical read-only arguments. Exempt known polling tools or use a separate timeout-based retry policy rather than `max_identical_failures=2`.
- **Non-deterministic tool outputs:** If the user fixed a file between two identical `pytest` calls, reset the failure counter on file mutation — otherwise the breaker will block a genuinely valid re-run!

## Reference Primitive

- Runnable comparison: [`primitives/05_loop_breaker/`](../../primitives/05_loop_breaker/) (`NaiveRetryLoop` vs. `LoopBreaker`, `canonical_call_fingerprint`).

## Practical Checklist

- [ ] Canonicalize JSON arguments (`sort_keys=True`) before hashing for duplicate detection.
- [ ] Apply bounded exponential backoff on transient failures; never sleep indefinitely.
- [ ] Inject an explicit recovery hint telling the model *why* the retry was blocked.
- [ ] Emit a structured `stop_reason` whenever a breaker or budget halts execution.

---
**Prev:** [← 04 — Subagents, Async & Isolation](04-subagents-async-and-isolation.md) | **Next:** [06 — Security, Permissions & Sandboxing →](06-security-permissions-and-sandboxing.md)
