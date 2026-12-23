English | [简体中文](README.zh-CN.md)

# Primitive 04 — Subagent Context Isolation

Compares **monolithic single-thread transcript accumulation** (`naive.py`: `NaiveSingleThreadRunner`) against **isolated child message stacks returning bounded structured handoff packets** (`hardened.py`: `IsolatedSubagentRunner`, `SubagentHandoff`).

## Why It Matters

When exploratory grep dumps, dead-end debugging branches, and parallel subtask logs share the parent transcript, parent context balloons quickly and every downstream turn pays to re-read noise.

## What `hardened.py` Changes

1. **Isolated child stacks:** Each subtask runs inside an ephemeral message list discarded after completion (`4,128` raw child tokens kept out of parent in `make bench`).
2. **Bounded handoff contract:** Only a schema-validated `SubagentHandoff` (`task`, `status`, `summary`, `files_touched`, `open_errors`, `verification`, optional `worktree_id`) enters parent context.
3. **Frozen parent prefix:** Parent system prefix never changes across subagent invocations (`2 → 0` invalidations, parent reuse `0.8% → 54.0%`).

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
