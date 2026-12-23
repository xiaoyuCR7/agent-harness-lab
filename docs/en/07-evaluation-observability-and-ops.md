English | [简体中文](../zh-CN/07-evaluation-observability-and-ops.md)

# 07 — Evaluation, Observability & Ops

## Core Problem & Failure Mode

Teams ship prompt or harness tweaks based on vibes ("feels faster") and accidentally introduce silent regressions—doubling token spend, breaking cache prefixes, or dropping tail errors while pass rates stay flat.

## Architecture: Offline Replay + Quantitative Ablation Pipeline

```text
Recorded Fixtures (cassettes)
   |
   +--> Naive Variant    --+
   +--> Hardened Variant --+--> Unified Runner (eval/runner.py)
                                   |-- Cumulative & deduplicated tokens
                                   |-- Cache-prefix reuse & invalidations
                                   |-- Recall / safety / false-positive rates
                                   v
                            results/ (JSON + Markdown table + SVG chart)
                                   |
                                   v
                            CI Regression Gate (pytest + ruff + bench check)
```

## Token Deduplication & Honest Metrics

- Separate **total tokens sent**, **cached prefix tokens**, and **uncached new tokens**. Never report a higher *cache hit ratio* as a win when total tokens tripled.
- Track **both sides** of every trade-off:
  - Compaction: anchor recall **vs.** final checkpoint token overhead.
  - Lazy tool schema: cumulative tokens **vs.** search round-trips and prefix reuse ratio.
  - Permission sandbox: unsafe calls blocked **vs.** safe-command false positives.

## Production Failure Taxonomy

| Failure Class | Typical Root Cause | Primary Harness Mitigation |
| :--- | :--- | :--- |
| Constraint drift | Early rules evicted by sliding window | Structured compaction + anchor re-hydration (`01`) |
| Prefix thrashing | Volatile metadata or unsorted tool JSON | Frozen prefix + canonical serialization (`01`, `02`) |
| Blind tail loss | Silent character clipping of tool output | Head/tail preview + spill handle + cursor (`03`) |
| Context bloat | Subtask logs dumped into parent thread | Isolated child stacks + bounded handoff (`04`) |
| Doom loop | Blind retries on repeated failing calls | Canonical fingerprinting + circuit breaker (`05`) |
| Boundary escape | Prompt-only safety under injection | Fail-closed sandbox + secret redaction (`06`) |

## Pre-Launch Design Checklist

- [ ] Run deterministic offline ablations (`make bench`) on every harness PR before spending API credits.
- [ ] Pin model ID, harness version, and fixture checksums in every benchmark JSON artifact.
- [ ] Maintain separate unit tests for failure paths (`KeyError` on bad handles, `deny` on traversal, breaker stop conditions).
- [ ] Monitor no-action turns, prefix invalidation spikes, and redaction counts in production traces.

---
**Prev:** [← 06 — Security, Permissions & Sandboxing](06-security-permissions-and-sandboxing.md) | **Next:** —
