English | [简体中文](../zh-CN/07-evaluation-observability-and-ops.md)

# 07 — Evaluation, Observability & Ops

> **Motto:** *Measure both sides of every trade-off offline before paying for live API noise.*

> **You'll learn:** How to separate total tokens from cache-hit ratio, map production failures to specific harness primitives, and gate harness PRs cleanly.  
> **Symptom if skipped:** Shipping tweaks "by vibe" that double token spend, spike prefix invalidations, or silently drop tail errors while pass rates look flat.

## Core Problem & Failure Mode

Teams ship prompt or harness tweaks based on vibes ("feels faster") and accidentally introduce silent regressions — doubling token spend, breaking cache prefixes, or dropping tail errors while pass rates stay flat.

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

- Separate **total tokens sent**, **cached prefix tokens**, and **uncached new tokens**. Never report a higher *cache hit ratio* as a win when total tokens tripled (see `02_lazy_tool_schema`: `83.1% → 75.2%` ratio alongside `-72.5%` total tokens).
- Track **both sides** of every trade-off:
  - Compaction (`01`): anchor recall (`10.0% → 100.0%`) **vs.** final checkpoint token overhead (`968 → 1,149`).
  - Lazy tool schema (`02`): cumulative tokens (`61,152 → 16,832`) **vs.** search round-trips and prefix reuse ratio.
  - Permission sandbox (`06`): unsafe calls blocked (`0/7 → 7/7`) **vs.** safe-command false positives (`0/5`).
- Offline replay verifies *harness mechanics* with zero API cost; live evals (`LiveProviderAdapter` in `eval/metrics.py`) verify *model behavior and real billing*.

## Production Failure Taxonomy

| Failure Class | Typical Root Cause | Primary Harness Mitigation |
| :--- | :--- | :--- |
| Constraint drift | Early rules evicted by sliding window | Structured compaction + anchor re-hydration (`01`) |
| Prefix thrashing | Volatile metadata or unsorted tool JSON | Frozen prefix + canonical serialization (`01`, `02`) |
| Blind tail loss | Silent character clipping of tool output | Head/tail preview + spill handle + cursor (`03`) |
| Context bloat | Subtask logs dumped into parent thread | Isolated child stacks + bounded handoff (`04`) |
| Doom loop | Blind retries on repeated failing calls | Canonical fingerprinting + circuit breaker (`05`) |
| Boundary escape | Prompt-only safety under injection | Fail-closed sandbox + secret redaction (`06`) |

## Run It Yourself

```bash
make bench && make test && make lint
```

**Expected output (tail):**

```text
Wrote ablation reports to results
................                                                         [100%]
16 passed in 0.94s
All checks passed!
```

## Try It Yourself (2-Minute Mini-Exercise)

Add a single line asserting an invariant (for example, `prefix_invalidations == 0`) against `results/benchmark_summary.json` using Python, and verify how easily `make bench` doubles as a fast regression gate in CI.

## When NOT to Trust Offline Replay Alone

Never use offline deterministic replay to claim real-world task pass-rate improvements, exact dollar savings across vendors, or immunity to novel prompt injections. Run held-out live evaluations (as in [`NousResearch/hermes-agent`](https://github.com/nousresearch/hermes-agent)'s self-evolution workflow) before shipping major changes.

## Takeaway Checklist

- [ ] Run deterministic offline ablations (`make bench`) on every harness PR before spending API credits.
- [ ] Pin model ID, harness version, and fixture checksums in every benchmark JSON artifact.
- [ ] Maintain separate unit tests for failure paths (`KeyError` on bad handles, `deny` on traversal, breaker stop conditions).
- [ ] Monitor no-action turns, prefix invalidation spikes, and redaction counts in production traces.

---
**Prev:** [← 06 — Security, Permissions & Sandboxing](06-security-permissions-and-sandboxing.md) | **Home:** [README](../../README.md)
