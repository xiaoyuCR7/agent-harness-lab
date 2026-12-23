English | [简体中文](../zh-CN/04-subagents-async-and-isolation.md)

# 04 — Subagents, Async & Isolation

## Core Problem & Failure Mode

Running exploratory searches, test debugging, and multi-file audits inside a single shared conversation thread causes **context contamination**: noisy dead-end tool outputs stay in the parent context forever, inflating costs on every subsequent turn.

## Architecture: Isolated Child Stacks + Worktree Isolation

```text
Parent Thread (Frozen System Prefix + Goal + Constraints)
   |
   +--> Subagent A (ephemeral stack, worktree: wt-auth-01) ---> handoff JSON (bounded)
   +--> Subagent B (ephemeral stack, worktree: wt-db-02)   ---> handoff JSON (bounded)
   +--> Subagent C (ephemeral stack, worktree: wt-http-03) ---> handoff JSON (bounded)
   |
   v
Parent synthesizes 3 compact handoff packets (4,128 raw child tokens discarded)
```

In our offline benchmark (`04_subagent_isolation`), parent context drops from `5,232` to `638` tokens (`-87.8%`), messages drop from `40` to `4`, prefix invalidations drop from `2` to `0`, and parent prefix reuse rises from `0.8%` to `54.0%` while retaining `100%` of goal/constraint markers.

## The Structured Handoff Contract

Every subagent should return a fixed, bounded schema (`SubagentHandoff` in `primitives/04_subagent_isolation/hardened.py`) instead of free-form prose:

- `task`: concise subtask identifier
- `status`: `"ok" | "partial" | "blocked"`
- `summary`: capped summary (e.g., `<= 240` chars)
- `files_touched`: deduplicated workspace paths
- `open_errors`: unresolved errors only
- `verification`: exact test/check command outcome
- `worktree_id` (optional): isolated git worktree identifier for parallel edits

## Parallel Fan-Out & Background Tasks

- **Read-only fan-out:** Parallelize independent repo scans safely inside separate subagent stacks.
- **Write isolation:** Assign each parallel coding subagent its own `git worktree` so concurrent edits never collide on working-tree files or git index locks.
- **Async completion notifications:** Emit a single compact status packet when background jobs complete rather than polling raw logs inside the parent loop.
- **TTL awareness:** In Claude Code, subagents default to a **5m** prompt-cache TTL (vs. **1h** for main conversations on included subscription usage; [prompt caching docs](https://code.claude.com/docs/en/prompt-caching)).

## When NOT to Use Subagents

- **Tightly coupled sequential edits** where step 2 needs full line-by-line awareness of step 1's reasoning: handoff summaries lose subtle nuance.
- **Tiny single-file lookups:** Spinning up a child stack costs an extra system-prompt call. Minimalist harnesses like [Pi](https://github.com/earendil-works/pi) intentionally omit built-in subagents by default for this reason.

## Reference Primitive

- Runnable comparison: [`primitives/04_subagent_isolation/`](../../primitives/04_subagent_isolation/) (`NaiveSingleThreadRunner` vs. `IsolatedSubagentRunner`).

## Practical Checklist

- [ ] Pass parent goal and hard constraints explicitly into every child stack.
- [ ] Enforce hard character/item caps on handoff packets before injecting them into parent context.
- [ ] Never share a mutable working directory between two concurrent write-capable subagents.
- [ ] Keep the parent system prefix byte-identical across subagent invocations.

---
**Prev:** [← 03 — Context & Memory Engineering](03-context-and-memory-engineering.md) | **Next:** [05 — Control Loops, Retries & Budgets →](05-control-loops-retries-and-budgets.md)
