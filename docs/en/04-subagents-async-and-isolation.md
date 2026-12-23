English | [简体中文](../zh-CN/04-subagents-async-and-isolation.md)

# 04 — Subagents, Async & Isolation

> **Motto:** *Let children explore loudly; let only bounded facts return to the parent.*

> **You'll learn:** How isolated child stacks shrink parent context by 87.8% while keeping 100% of goals intact, and how to use `git worktree` for parallel write safety.  
> **Symptom if skipped:** Noisy search/debug transcripts pile up in one thread, inflating every subsequent turn and breaking the parent prompt cache.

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

## The Structured Handoff Contract

Every subagent should return a fixed, bounded schema (`SubagentHandoff` in [`primitives/04_subagent_isolation/hardened.py`](../../primitives/04_subagent_isolation/hardened.py)) instead of free-form prose:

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
- **TTL awareness:** In Claude Code, subagents default to a **5m** prompt-cache TTL (vs. **1h** for main conversations on included subscription usage; [prompt caching docs](https://code.claude.com/docs/en/prompt-caching)).

## Run It Yourself

```bash
python3 -c "from eval.runner import run_subagent_isolation_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**Expected output (excerpt):**

```json
{
  "naive": {
    "parent_tokens": 5232,
    "parent_message_count": 40,
    "cache_prefix_reuse_ratio": 0.0078,
    "prefix_invalidations": 2,
    "goal_retention": 1.0
  },
  "hardened": {
    "parent_tokens": 638,
    "parent_message_count": 4,
    "handoff_count": 3,
    "cache_prefix_reuse_ratio": 0.54,
    "prefix_invalidations": 0,
    "goal_retention": 1.0
  }
}
```

## Try It Yourself (2-Minute Mini-Exercise)

Inspect `IsolatedSubagentRunner(parent_system_prompt, goal, constraints)` in [`primitives/04_subagent_isolation/hardened.py`](../../primitives/04_subagent_isolation/hardened.py). Run it with an extra subtask whose raw output is 500 lines and verify `len(runner.snapshot().parent_messages)` (the `parent_message_count` metric) grows by only **1** handoff message.

## When NOT to Use Subagents

- **Tightly coupled sequential edits** where step 2 needs full line-by-line awareness of step 1's reasoning.
- **Tiny single-file lookups:** Spinning up a child stack costs an extra system-prompt call. Minimalist harnesses like [Pi](https://github.com/earendil-works/pi) omit built-in subagents by default for this reason.

## Reference Primitive

- Runnable comparison: [`primitives/04_subagent_isolation/`](../../primitives/04_subagent_isolation/) (`NaiveSingleThreadRunner` vs. `IsolatedSubagentRunner`).

## Takeaway Checklist

- [ ] Pass parent goal and hard constraints explicitly into every child stack.
- [ ] Enforce hard character/item caps on handoff packets before injecting them into parent context.
- [ ] Never share a mutable working directory between two concurrent write-capable subagents.
- [ ] Keep the parent system prefix byte-identical across subagent invocations.

---
**Prev:** [← 03 — Context & Memory Engineering](03-context-and-memory-engineering.md) | **Next:** [05 — Control Loops, Retries & Budgets →](05-control-loops-retries-and-budgets.md)
