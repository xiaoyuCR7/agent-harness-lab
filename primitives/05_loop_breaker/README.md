English | [简体中文](README.zh-CN.md)

# Primitive 05 — Control-Loop Breaker & Retry Discipline

Compares a **naive blind retry loop** (`naive.py`: `NaiveRetryLoop`) against **canonicalized argument fingerprinting, repeated-error detection, exponential backoff, budget caps, and recovery-hint injection** (`hardened.py`: `LoopBreaker`, `canonical_call_fingerprint`).

## Why It Matters

Unbounded retries on identical failing calls—especially when JSON key ordering varies across turns—produce "doom loops" that burn tokens with zero forward progress.

## What `hardened.py` Changes

1. **Canonical fingerprinting:** Hashes `(tool, canonical_json(args))` so reordered keys or whitespace still map to the same fingerprint.
2. **Repeated-error detection & backoff:** Computes bounded exponential backoff (`base * 2^(n-1)`, capped) and attaches actionable recovery hints steering the agent to pivot.
3. **Hard circuit breaker:** Halts repeated failing calls once `max_identical_failures` or `token_budget` is reached, returning a clear `stop_reason` (wasted calls `7 → 1`, wasted tokens `399 → 57` in `make bench`).

## When NOT to Use

Do not apply strict identical-call limits to legitimate read-only polling tools (CI/health checks), and reset failure counts after workspace file edits invalidate the prior failure state.

## Usage

```python
from primitives import load_primitive

hard_mod = load_primitive("05_loop_breaker", "hardened")
breaker = hard_mod.LoopBreaker(max_identical_failures=2, token_budget=2000)
```

---
**Related tutorial:** [05 — Control Loops, Retries & Budgets](../../docs/en/05-control-loops-retries-and-budgets.md) | **Home:** [README](../../README.md)
