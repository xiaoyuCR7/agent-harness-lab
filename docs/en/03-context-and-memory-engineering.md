English | [简体中文](../zh-CN/03-context-and-memory-engineering.md)

# 03 — Context & Memory Engineering

> **Motto:** *Compact prose aggressively, preserve invariants religiously, and never truncate silently.*

> **You'll learn:** How to organize a four-layer coding-agent memory hierarchy (`AGENTS.md` / scratchpad / spilled logs / checkpoints), why anchor-preserving compaction retains **100.0%** of rules/edits/errors/skills, and how spill-to-disk pagination trims log context by **87.6%** while keeping tail failures intact.  
> **Symptom if skipped:** Mid-session rule amnesia ("Wait, why did it modify `migrations/0001_initial.sql`?") and confident hallucinations after silent log clipping slices off `FAILED` summaries.

---

## 1. The Four-Layer Memory Hierarchy

Most teams confuse *context window* with *memory*. Production coding agents treat memory as four distinct tiers ordered by volatility, durability, and retrieval cost:

```text
Layer 1: Working Context (Active KV-cached turn payload)
  - System prompt, pinned tools, <compaction_checkpoint>, last N raw turns
  - Fast, expensive per turn; must stay bounded.

Layer 2: Structured Compaction Checkpoint (In-session durable state)
  - Hard constraints, modified file list, unresolved errors, active_skills
  - Survives eviction via PreCompact hook + re-hydration preamble.

Layer 3: Filesystem-as-Memory (Workspace artifacts on disk)
  - Repo rules (AGENTS.md / CLAUDE.md), scratchpad / progress.md,
    spilled tool logs (spill_<hash>.log) read on demand via cursor.
  - Infinite capacity, zero idle token cost, human-inspectable with git.

Layer 4: Cross-Session Memory (Long-lived project notes & skill ledgers)
  - Distilled conventions, past post-mortems, reusable verified skills.
  - Promote facts ONLY after human or regression-test validation.
```

### Eager Injection vs. Grep/Ripgrep vs. Vector RAG

| Retrieval Mechanism | Latency / Infra | Exact Symbol / Path Recall | Failure Mode |
| :--- | :---: | :---: | :--- |
| **Eager pre-injection** | Zero | Perfect (if it fits) | Context bloat, stale docs, cache churn |
| **Filesystem `rg` / `glob`** | Very low, zero DB | **Exact** | Misses conceptual synonyms |
| **Vector RAG embeddings** | Index + sync cost | Weak on identifiers/lines | Stale chunks after edits, silent misses |

For codebases under ~1M LOC, **deterministic filesystem search (`rg`/`glob`) + short layered `AGENTS.md` + spill-to-disk handles** routinely beats vector RAG on accuracy, freshness, and operational simplicity.

---

## 2. Two Silent Bugs That Destroy Long Sessions

1. **Constraint & error amnesia:** Sliding-window truncation evicts early user rules (`MUST NOT add third-party runtime dependencies`), edited file paths, open errors, and active skills verbatim. Notice that Naive looks *shorter* (`773` vs. `954` tokens) only because it silently forgets `90.0%` of the anchors!
2. **Silent output truncation:** Dumping 60 KB of `pytest` / build stdout blows past budgets immediately; conversely, silent `output[:10_240]` byte slicing chops off the closing `FAILED` summary without telling the model anything was omitted.

```text
Evicted Turns ---> [PreCompact Hook] ---> [extract_anchors()]
                                            |- constraints
                                            |- files_modified
                                            |- open_errors (unresolved only!)
                                            |- active_skills
                                                  |
[Frozen System Prefix] + [<compaction_checkpoint>] + [Recent N Raw Turns]

Large Tool Output (> 10 KiB or > 256 lines)
  |-- Full unmodified text ---> disk: spill_<hash>.log
  |-- Bounded preview      ---> [head 20 lines] ... [truncated + handle + cursor] ... [tail 25 lines]
```

> **Real-world grounding:** OpenAI Codex CLI caps output at **256 lines or 10 KiB** (whichever hits first), retaining first 128 + last 128 lines ([`openai/codex#6426`](https://github.com/openai/codex/issues/6426)). Cursor saves oversized MCP responses to a workspace file with a pointer and marks clipped descriptions with `... [truncated]` ([forum post](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)). The Active Skill Ledger pattern keeps a compact `<active_skills>` preamble across compaction checkpoints ([post](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)).

---

## 3. Code Walkthrough: Primitive 01 — Context Compaction

Compare [`primitives/01_context_compaction/naive.py`](../../primitives/01_context_compaction/naive.py) vs. [`hardened.py`](../../primitives/01_context_compaction/hardened.py).

### 3.1 Filtering Resolved Errors & Merging Across Rounds

A subtle bug in naive anchor extractors is keeping *already-fixed* errors forever, confusing the model into re-debugging solved issues. `extract_anchors()` solves this explicitly:

```python
for msg in all_messages:
    content = str(msg.get("content", ""))
    tags = msg.get("tags", [])
    if "error_resolved" in tags or _RESOLVED_RE.search(content):
        for err_id in msg.get("resolves", []):
            resolved_markers.add(str(err_id))
```

In `fixtures/refactoring_session.json`, `m3` throws a `TypeError`, `m4` carries `"resolves": ["m3"]`, and `m5` throws an unresolved `AssertionError`. Only `m5` survives into `open_errors`.

Across repeated compactions, `HardenedCompactor` merges newly extracted anchors into `self._anchors` so Round 2 compaction cannot erase Round 1 constraints:

```python
for field_name in ("constraints", "file_edits", "open_errors", "active_skills"):
    merged = getattr(self._anchors, field_name)
    for value in getattr(extracted, field_name):
        _dedupe_append(merged, value)
```

### 3.2 Real Rendered `<compaction_checkpoint>` Output

Generated directly from `HardenedCompactor` on `fixtures/refactoring_session.json`:

```xml
<compaction_checkpoint>
constraints:
  - Refactor the billing ledger module to support idempotency keys. CONSTRAINT: MUST NOT add any third-party runtime dependencies. CONSTRAINT: MUST preserve backwards compatibility for LedgerClient.post_entry(). CONSTRAINT: NEVER modify migrations/0001_initial.sql.
  - CONSTRAINT: Keep all audit log timestamps in UTC ISO-8601 format.
files_modified:
  - src/billing/ledger.py
  - src/billing/types.py
  - src/billing/service_9.py
  - src/billing/service_13.py
open_errors:
  - pytest run #2: AssertionError: duplicate key 'req-99' created 2 rows instead of 1 in tests/test_idempotency.py:88
active_skills:
  - safe-refactor
</compaction_checkpoint>
```

Notice `src/billing/store.py` stays in the raw tail (`keep_last_n=6`), while the four earlier edits, both constraint turns, the open `AssertionError`, and the `safe-refactor` skill stay pinned above the tail.

---

## 4. Code Walkthrough: Primitive 03 — Output Pagination & Spill-to-Disk

Compare [`primitives/03_output_pagination/naive.py`](../../primitives/03_output_pagination/naive.py) vs. [`hardened.py`](../../primitives/03_output_pagination/hardened.py).

### 4.1 Content-Addressed Handles & Opaque Cursors

When `raw_bytes > self.max_bytes` (`10_240`) or `total_lines > self.max_lines` (`256`), `HardenedOutputHandler.handle()` persists the exact bytes unmodified and emits an opaque URL-safe base64 cursor pointing to the first omitted line:

```python
digest = sha256_prefix(f"{label}:{output}", length=12)
handle_id = f"spill_{digest}"
spill_path = self.spill_dir / f"{handle_id}.log"
spill_path.write_text(output, encoding="utf-8")

head = lines[: self.head_lines]
tail = lines[-self.tail_lines :] if total_lines > self.head_lines else []
omitted = max(0, total_lines - len(head) - len(tail))
next_cursor = _encode_cursor(len(head)) if omitted > 0 else None
```

### 4.2 Real Rendered Preview (`pytest_420_run`, 433 lines / 27,897 bytes)

```text
$ pytest -vv tests/
platform linux -- Python 3.11.2, pytest-8.3.0
rootdir: /workspace/billing-service
collected 420 items
... [head lines 5–20 omitted here for display] ...
... [truncated: omitted 388 lines | total 433 lines, 27897 bytes | handle=spill_aef24ec6440d | next_cursor=MjA | hint: call read_page(handle_id, cursor) to inspect middle lines] ...
... [tail lines 409–429 omitted here for display] ...
E   AssertionError: assert 2 == 1
=========================== short test summary info ============================
FAILED tests/test_idempotency.py::test_concurrent_post_entry - AssertionError
========================= 1 failed, 419 passed in 14.22s =======================
```

Decoding `MjA` yields `20` (zero-indexed line immediately following the 20-line head). Calling `read_page("spill_aef24ec6440d", cursor="MjA", limit_lines=60)` walks straight through the middle without losing a single byte — recovering **2/2** buried `ROOT_CAUSE_NEEDLE` markers in `make bench` (`7` pagination reads total).

---

## 5. Prompt-Cache Hygiene Rules for Compaction

- **Keep `AGENTS.md` / `CLAUDE.md` static:** No timestamps, random IDs, or dynamic `git status` dumps inside Zone 1.
- **Compact while cache is warm:** In Claude Code, `/compact` replaces conversation history (invalidating Zone 3, though the summarization call itself reads the warm cached prefix), while `/rewind` truncates back to an already-cached prefix ([prompt caching docs](https://code.claude.com/docs/en/prompt-caching)).
- **Verify hook semantics:** In Gemini CLI, `PreCompress` is **advisory only**—it cannot block/modify compression or inject `additionalContext` ([hooks docs](https://geminicli.com/docs/hooks/reference/)). Store external snapshots or trigger re-hydration through mechanisms your target runtime actually supports.

---

## 6. Trade-offs Summary (`v0.3.0` Measured)

| Strategy | Anchor / Tail Recall | Context Size | Trade-off |
| :--- | :---: | ---: | :--- |
| Sliding-window tail truncation | `10.0%` | `773` tok | Silently drops constraints & open errors |
| Anchor-preserving checkpoint | **`100.0%`** | `954` tok (`+181`) | Needs resolved-error filtering |
| Raw unbounded stdout (2 logs) | `2/2` tail | `22,279` tok | Triggers premature compaction |
| Silent `10 KiB` clip | **`0/2`** tail | Bounded | Hides failure summaries silently |
| Head/tail + spill + cursor | **`2/2` tail + `2/2` middle** | **`2,765` tok (`-87.6%`)** | Extra `read_page` call for middle lines |

---

## 7. Run It Yourself

```bash
python3 -c "from eval.runner import run_compaction_ablation as c, run_output_pagination_ablation as p; import json; print(json.dumps({'01': c()['hardened'], '03': p()['hardened']}, indent=2))"
```

**Expected output:**

```json
{
  "01": {
    "final_tokens": 954,
    "dropped_messages": 15,
    "constraint_recall": 1.0,
    "file_recall": 1.0,
    "error_recall": 1.0,
    "overall_anchor_recall": 1.0,
    "cache_prefix_reuse_ratio": 0.3391,
    "prefix_invalidations": 0,
    "pre_compact_hook_calls": 12,
    "active_skills_retained": [
      "safe-refactor"
    ]
  },
  "03": {
    "total_preview_bytes": 7115,
    "total_initial_tokens": 2765,
    "tail_errors_retained": 2,
    "spilled_artifacts": 2,
    "middle_needles_recovered": 2,
    "pagination_reads_to_locate": 7,
    "truncation_disclosed": true
  }
}
```

---

## 8. Try It Yourself (2-Minute Mini-Exercise)

Feed a 300-line log string into `HardenedOutputHandler` with tight thresholds (`max_lines=100, head_lines=10, tail_lines=10`), verify line 300 stays visible in the initial preview, and recover line 150 via `read_page`:

```bash
python3 -c "import tempfile; from primitives import load_primitive; H=load_primitive('03_output_pagination','hardened').HardenedOutputHandler; log='\n'.join(f'line {i:03d}' for i in range(1,301)); td=tempfile.TemporaryDirectory(); h=H(spill_dir=td.name,max_bytes=4096,max_lines=100,head_lines=10,tail_lines=10); r=h.handle(log); p=h.read_page(r.handle_id,r.next_cursor,limit_lines=150); print('tail_ok:', 'line 300' in r.text, 'mid_ok:', 'line 150' in p.text, 'omitted:', r.omitted_lines, 'cursor:', r.next_cursor)"
```

<details>
<summary>Show expected output & takeaway</summary>

```text
tail_ok: True mid_ok: True omitted: 280 cursor: MTA
```

`MTA` decodes from base64 to `"10"`, pointing straight to line 11 (index 10). Only `20` lines entered initial context (`280` omitted), yet `line 300` was immediately visible and `line 150` stayed 100% recoverable.

</details>

---

## 9. When NOT to Use These Strategies

- **Avoid premature compaction** below ~50% of your context budget: every summarization or eviction loses nuance.
- **Avoid spill-to-disk handles** in stateless single-shot webhooks where the model has no follow-up tool call to invoke `read_page`.
- **Avoid regex-only anchor extraction in messy prose:** Combine deterministic metadata tags (`files_modified`, `resolves`, `active_skills`) with lightweight structured checkpoint validation so implicit user constraints are never missed.

---

## Reference Primitives

- Compaction: [`primitives/01_context_compaction/`](../../primitives/01_context_compaction/) (`NaiveCompactor` vs. `HardenedCompactor`)
- Output pagination: [`primitives/03_output_pagination/`](../../primitives/03_output_pagination/) (`NaiveOutputHandler` vs. `HardenedOutputHandler`)

## Takeaway Checklist

- [ ] Separate working context, compaction checkpoint, filesystem artifacts, and cross-session memory.
- [ ] Filter out resolved errors before persisting `open_errors` across compaction rounds.
- [ ] Re-hydrate `active_skills`, modified files, and hard constraints on every post-compaction turn.
- [ ] Never truncate tool outputs silently; always return `truncated`, counts, `handle_id`, and `next_cursor`.
- [ ] Retain both **head** (command context) and **tail** (exit status / failure summary).

---
**Prev:** [← 02 — Tool Design & Schema Loading](02-tool-design-and-schema-loading.md) | **Next:** [04 — Subagents, Async & Isolation →](04-subagents-async-and-isolation.md)
