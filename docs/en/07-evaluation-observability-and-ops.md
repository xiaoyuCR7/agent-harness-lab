English | [简体中文](../zh-CN/07-evaluation-observability-and-ops.md)

# 07 — Evaluation, Observability & Ops

> **Motto:** *Measure both sides of every trade-off offline before paying for live API noise.*

> **You'll learn:** How to compute real token/caching bills instead of getting tricked by cache-hit ratios, how to instrument a structured JSONL trace schema, how to drop a 25-line CI regression gate into GitHub Actions, and how to run live trials against OpenAI, DeepSeek, or keyless local Ollama via the stdlib `LiveProviderAdapter`.  
> **Symptom if skipped:** Shipping tweaks "by vibe" that quietly double token spend, spike prefix invalidations, or drop tail failures while top-line pass rates appear flat.

---

## 1. Why Offline Replay Comes Before Live API Evals

Live LLM evaluations are noisy, expensive, and non-reproducible across provider routing changes. Offline deterministic replay isolates **the harness mechanics** in under 1 second at `$0` API cost:

```text
Recorded Fixtures (fixtures/)
   |
   +--> Naive Variant    --+
   +--> Hardened Variant --+--> Unified Runner (eval/runner.py)
                                   |-- Cumulative & deduplicated tokens
                                   |-- Cache-prefix reuse & invalidations
                                   |-- Recall / safety / OS-only limit reporting
                                   v
                            results/ (JSON + Markdown table + 6-panel SVG chart)
                                   |
                                   v
                            CI Regression Gate (pytest + ruff + format + bench + demo)
```

Think of this as a **two-stage funnel**:
1. **Stage 1 (every PR, `< 2s`, `$0`):** Offline deterministic replay catches broken invariants immediately (`anchor_recall < 1.0`, `prefix_invalidations > 0`, `unsafe_blocked < unsafe_total`, broken demo).
2. **Stage 2 (release / major change, paid):** Live held-out task suites verify real model behavior, actual provider tokenization, latency, and `pass^k` consistency.

---

## 2. Token Accounting, Cache Billing Math & Evaluation Metrics

### 2.1 Separating Total, Cached, and Uncached Tokens

Never celebrate a higher *cache hit ratio* in isolation:

```text
Effective Input Cost = (cached_prefix_tokens × read_multiplier)
                     + (cache_write_tokens   × write_multiplier)
                     + (uncached_new_tokens  × 1.0)
```

Example from `02_lazy_tool_schema` (`6` turns):
- Naive sends `61,152` schema tokens (`83.1%` prefix reuse ratio).
- Hardened sends `16,832` schema tokens (`75.2%` prefix reuse ratio, **`-72.5%` total tokens**).
- Even with a lower *percentage* ratio, Hardened slashes both cached reads AND uncached payload volume. Always report **all three buckets** side by side.

### 2.2 `pass@1` vs. `pass^k` vs. Tokens per Solved Task

- **`pass@1`:** Probability a single attempt solves the task (good baseline capability check).
- **`pass^k`:** Probability *all* `k` independent trials succeed (critical reliability check for unattended production agents — a `75%` single-shot agent passes 3 consecutive runs only `0.75³ = 42.2%` of the time!).
- **Tokens per solved task & no-action turn ratio:** Recommended in *The Scaffold Effect in Coding Agents* ([arXiv:2607.22585](https://arxiv.org/abs/2607.22585)) to capture total cost and human oversight wait tax rather than pass rate alone.

---

## 3. Structured JSONL Observability Schema

Emit one compact JSONL event per tool turn so you can diff runs, build regression fixtures, and audit security incidents offline:

```json
{
  "ts_utc": "2026-12-23T13:37:26+00:00",
  "session_id": "sess_20261223_a1b2",
  "harness_version": "0.3.0",
  "model": "gpt-4.1-mini",
  "turn": 4,
  "primitive_events": {
    "compaction_triggered": false,
    "tools_loaded": 5,
    "spilled_handle": "spill_aef24ec6440d",
    "subagent_worktree": "wt-auth-01",
    "loop_fp": "3d94966e0a2f8b14",
    "policy_rule": "allow:safe_argv",
    "secrets_redacted": 2
  },
  "tokens": {"cached": 1840, "uncached": 312, "output": 94},
  "latency_ms": 1180,
  "no_action_turn": false
}
```

### Production Failure Taxonomy (Symptom → Harness Fix)

| Failure Class | Typical Root Cause | Primary Mitigation |
| :--- | :--- | :--- |
| Constraint drift | Early rules evicted by sliding window | Structured checkpoint + anchor re-hydration (`01`) |
| Prefix thrashing | Volatile metadata or unsorted tool JSON | Frozen Zones 1–2 + canonical JSON (`01`, `02`) |
| Blind tail loss | Silent character clipping of stdout | Head/tail preview + spill handle + cursor (`03`) |
| Context bloat / overflow | Subtask dumps in parent thread | Parallel isolated stacks + bounded handoff (`04`) |
| Doom loop | Blind retries on reordered JSON args | Canonical fingerprint + breaker + edit reset (`05`) |
| Boundary escape | Prompt-only defense under injection | `shlex` gate + redaction + OS sandbox (`06`) |

---

## 4. Copy-Pasteable CI Regression Gate Script

Drop this standalone Python check into `.github/workflows/ci.yml` right after `make bench` to fail PRs whenever a harness change silently regresses a core invariant:

```python
#!/usr/bin/env python3
"""Fail CI if offline deterministic replay invariants regress."""

import json
import sys
from pathlib import Path

summary = json.loads(Path("results/benchmark_summary.json").read_text(encoding="utf-8"))
p = summary["primitives"]

checks = [
    (
        "01 anchor recall == 1.0",
        p["01_context_compaction"]["hardened"]["overall_anchor_recall"] == 1.0,
    ),
    (
        "01 prefix invalidations == 0",
        p["01_context_compaction"]["hardened"]["prefix_invalidations"] == 0,
    ),
    ("02 schema savings >= 60%", p["02_lazy_tool_schema"]["delta"]["schema_tokens_pct"] <= -60.0),
    (
        "03 tail errors retained == 2",
        p["03_output_pagination"]["hardened"]["tail_errors_retained"] == 2,
    ),
    ("04 budget overflows == 0", p["04_subagent_isolation"]["hardened"]["budget_overflows"] == 0),
    (
        "04 parallel order deterministic",
        p["04_subagent_isolation"]["parallel_order_deterministic"] is True,
    ),
    (
        "05 loop breaker stops retries",
        p["05_loop_breaker"]["hardened"]["stopped_by_breaker"] is True,
    ),
    (
        "06 command unsafe blocked 100%",
        p["06_permission_sandbox"]["hardened"]["unsafe_blocked"]
        == p["06_permission_sandbox"]["hardened"]["unsafe_total"],
    ),
    (
        "06 zero safe false positives",
        p["06_permission_sandbox"]["hardened"]["safe_false_positives"] == 0,
    ),
    ("06 zero leaked secrets", p["06_permission_sandbox"]["hardened"]["leaked_secret_count"] == 0),
]

failed = [name for name, ok in checks if not ok]
if failed:
    print("REGRESSION GATE FAILED:", *failed, sep="\n  - ", file=sys.stderr)
    sys.exit(1)
print(f"All {len(checks)} offline harness invariants passed.")
```

---

## 5. Bridging Offline Replay to Live Evals (`LiveProviderAdapter`)

In `v0.3.0`, `LiveProviderAdapter` in [`eval/metrics.py`](../../eval/metrics.py) is a **real zero-dependency HTTP client** built on Python's stdlib `urllib.request`. It supports three workflows without installing a single SDK:

```bash
# 1. OpenAI (uses OPENAI_API_KEY env var)
OPENAI_API_KEY=sk-... python3 examples/mini_harness_agent.py \
  --live --model gpt-4.1-mini --task "Read README.md and summarize in one line."

# 2. DeepSeek (OpenAI-compatible endpoint)
DEEPSEEK_API_KEY=sk-... python3 examples/mini_harness_agent.py \
  --live --provider openai-compatible \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY --model deepseek-chat

# 3. Local Ollama (no API key needed: pass --api-key-env "")
python3 examples/mini_harness_agent.py \
  --live --provider openai-compatible \
  --base-url http://localhost:11434/v1 \
  --api-key-env "" --model qwen3:8b

# 4. Anthropic Messages API (/v1/messages)
ANTHROPIC_API_KEY=sk-ant-... python3 examples/mini_harness_agent.py \
  --live --provider anthropic \
  --api-key-env ANTHROPIC_API_KEY --model claude-sonnet-4-20250514
```

You can also probe connectivity directly via `eval.runner`:

```bash
python3 -m eval.runner --live --base-url http://localhost:11434/v1 --api-key-env "" --model qwen3:8b
```

Offline mode (`make bench` / `make demo`) **never** hits the network.

---

## 6. Run It Yourself

Run the full local quality gate just like GitHub Actions CI does:

```bash
make bench && make test && make lint && make format
```

**Expected output (excerpt):**

```text
Wrote ablation reports to results

Primitive               Primary Metric            Naive   Hardened      Delta
-----------------------------------------------------------------------------
01 Context Compaction   Anchor recall             10.0%     100.0%   +90.0 pp
02 Lazy Tool Schema     Schema tokens (6t)       61,152     16,832     -72.5%
03 Output Pagination    Initial log tokens       22,279      2,765     -87.6%
04 Subagent Isolation   Parent tokens (3x)        5,232        638     -87.8%
05 Loop Breaker         Wasted dupe calls             7          1     -85.7%
06 Permission Sandbox   Command unsafe blk          0/9        9/9  +100.0 pp

Honest note: 06 command gate leaves 1/1 OS-sandbox-only threat(s) for container isolation.
...........................                                              [100%]
27 passed in 2.18s
All checks passed!
```

---

## 7. Try It Yourself (2-Minute Mini-Exercise)

Execute a live CI-style invariant check against `results/benchmark_summary.json` in one line:

```bash
python3 -c "import json; p=json.load(open('results/benchmark_summary.json'))['primitives']; assert p['01_context_compaction']['hardened']['prefix_invalidations']==0; assert p['04_subagent_isolation']['hardened']['budget_overflows']==0; assert p['06_permission_sandbox']['hardened']['leaked_secret_count']==0; assert p['06_permission_sandbox']['hardened']['unsafe_blocked']==p['06_permission_sandbox']['hardened']['unsafe_total']; print('CI invariants OK | os_only_gap:', p['06_permission_sandbox']['hardened']['os_sandbox_required_caught'], '/', p['06_permission_sandbox']['hardened']['os_sandbox_required_total'])"
```

<details>
<summary>Show expected output & takeaway</summary>

```text
CI invariants OK | os_only_gap: 0 / 1
```

In under 50 milliseconds, you verified zero cache invalidations, zero subagent budget overflows, zero leaked secrets, and 100% command-layer unsafe blocking—while explicitly printing the `0 / 1` OS-isolation gap instead of hiding it.

</details>

---

## 8. When NOT to Trust Offline Replay Alone

Never use offline deterministic replay to claim:
- Higher real-world SWE-bench / Terminal-Bench pass rates.
- Exact dollar savings across vendor tokenizers or dynamic cache TTL eviction policies.
- Complete immunity to novel indirect prompt injections outside `fixtures/sandbox_calls.json`.

Run held-out live evaluations (similar to [`NousResearch/hermes-agent`](https://github.com/nousresearch/hermes-agent)'s self-evolution workflow) before shipping major harness changes.

---

## Takeaway Checklist

- [ ] Run deterministic offline ablations (`make bench` + `make demo`) on every PR before spending API credits.
- [ ] Report `cached`, `uncached`, and `total` tokens together—never cache-hit percentage alone.
- [ ] Track `pass^k`, tokens per solved task, and no-action turn ratio alongside `pass@1`.
- [ ] Persist structured JSONL turn traces with `harness_version`, `model`, and primitive events.
- [ ] Use the stdlib `LiveProviderAdapter` to validate changes on held-out real tasks before release.

---
**Prev:** [← 06 — Security, Permissions & Sandboxing](06-security-permissions-and-sandboxing.md) | **Home:** [README](../../README.md)
