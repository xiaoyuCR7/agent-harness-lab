English | [简体中文](README.zh-CN.md)

# Primitive 04 — Subagent Context Isolation

Compares **honest monolithic single-thread execution** (`naive.py`: `NaiveSingleThreadRunner`) against **isolated parallel child message stacks returning bounded structured handoff packets** (`hardened.py`: `IsolatedSubagentRunner`, `SubagentHandoff`).

## Why It Matters

When exploratory grep dumps, dead-end debugging branches, and parallel subtask logs share the parent transcript, parent context balloons quickly, overflows working token budgets, and drowns out decision-relevant signal.

## What `hardened.py` Changes

1. **No strawman baseline:** Both `naive.py` and `hardened.py` freeze `parent_system_prompt` honestly (`0 → 0` prefix invalidations in `v0.3.0`).
2. **Isolated child stacks & parallel fan-out:** `run_subtasks_parallel(...)` runs subtasks via `ThreadPoolExecutor` and merges handoffs in deterministic input order (`4,128` raw child tokens kept out of parent in `make bench`).
3. **Bounded handoff contract:** Only a capped `SubagentHandoff` (`task`, `status`, `summary`, `files_touched`, `open_errors`, `verification`, optional `worktree_id`) enters parent context.
4. **Measured budget & signal gains:** Parent tokens drop `5,232 → 638 (-87.8%)`, messages drop `40 → 4`, budget overflows `@2,500` drop `2 → 0`, and signal ratio jumps `1.1% → 64.6%`.

## When NOT to Use

Avoid subagent isolation for small single-file lookups or tightly coupled sequential edits where the next step needs line-by-line reasoning from the previous step.

## Usage

```python
from primitives import load_primitive

hard_mod = load_primitive("04_subagent_isolation", "hardened")
runner = hard_mod.IsolatedSubagentRunner(
    parent_system_prompt="...",
    goal="Audit auth and DB layers",
    constraints=["No breaking API changes"],
)
```

---
**Related tutorial:** [04 — Subagents, Async & Isolation](../../docs/en/04-subagents-async-and-isolation.md) | **Home:** [README](../../README.md)
