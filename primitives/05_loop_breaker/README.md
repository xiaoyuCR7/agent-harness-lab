English | [简体中文](README.zh-CN.md)

# Primitive 05 — Control-Loop Breaker & Retry Discipline

Compares a **naive blind retry loop** (`naive.py`) against **canonicalized argument fingerprinting, repeated-error detection, exponential backoff, budget caps, and recovery-hint injection** (`hardened.py`).

## Why It Matters

Unbounded retries on identical failing calls—especially when JSON key ordering varies across turns—produce "doom loops" that burn thousands of tokens with zero forward progress.

## What `hardened.py` Changes

1. **Canonical fingerprinting:** Hashes `(tool, canonical_json(args))` so reordered keys or whitespace still map to the same fingerprint.
2. **Repeated-error detection & backoff:** Computes bounded exponential backoff (`base * 2^(n-1)`, capped) and attaches actionable recovery hints steering the agent to pivot.
3. **Hard circuit breaker:** Halts repeated failing calls once `max_identical_failures` or `token_budget` is reached, returning a clear `stop_reason`.
