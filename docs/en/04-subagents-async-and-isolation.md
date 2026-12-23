English | [简体中文](../zh-CN/04-subagents-async-and-isolation.md)

# 04 — Subagents, Async & Isolation

> **Motto:** *Let children explore loudly; let only bounded facts return to the parent.*

> **You'll learn:** Why subagent isolation wins *without* strawman cache invalidation tricks, how `ThreadPoolExecutor` fans out subtasks while keeping merge order deterministic, how to run parallel coding agents safely inside `git worktree`, and when Claude Code's `5m` subagent TTL affects cost.  
> **Symptom if skipped:** Three exploratory audits flood the parent thread with 4,128 tokens of grep noise, overflowing your working budget twice and diluting attention away from the actual goal.

---

## 1. The Real Problem (Without Strawman Benchmarks)

An honest critique of naive single-thread execution is **not** that developers put `[turns=N]` inside their system prompt—that would be a strawman. Both naive and hardened runners in `v0.3.0` keep `parent_system_prompt` strictly frozen (`0 → 0` prefix invalidations!).

The real failure modes of monolithic single-thread execution are:

1. **Parent context bloat:** Three 12-step grep scans dump **5,232 tokens (`40` messages)** into the parent thread, overflowing a `2,500`-token working budget **twice** (`budget_overflows: 2 → 0`).
2. **Signal-to-noise collapse:** Useful decision state drops to **1.1%** (`signal_ratio: 0.0109`) inside naive history vs. **64.6%** (`0.6458`) when only the goal + bounded handoffs live in the parent transcript.
3. **Serialized latency & index races:** Independent audits run sequentially when isolated workers could fan out concurrently—and concurrent *writes* sharing one working directory corrupt each other's files and `.git/index.lock`.

```text
Parent Thread (Frozen System Prefix + Goal + Constraints)
   |
   +--> Thread 1: Subagent A (ephemeral stack, wt-auth-01) ---> handoff JSON (<= 240 chars summary)
   +--> Thread 2: Subagent B (ephemeral stack, wt-db-02)   ---> handoff JSON (<= 240 chars summary)
   +--> Thread 3: Subagent C (ephemeral stack, wt-http-03) ---> handoff JSON (<= 240 chars summary)
   |
   v
Deterministic ordered merge -> Parent holds 4 msgs (638 tok) | 4,128 raw child tok discarded
```

---

## 2. The Bounded Structured Handoff Contract

Never let a child agent return an unconstrained wall of prose. Enforce a strict, bounded contract (`SubagentHandoff` in [`primitives/04_subagent_isolation/hardened.py`](../../primitives/04_subagent_isolation/hardened.py)):

```python
@dataclass(frozen=True)
class SubagentHandoff:
    task: str
    status: str  # "ok" | "partial" | "blocked"
    summary: str  # capped at MAX_SUMMARY_CHARS (240)
    files_touched: list[str]  # deduplicated, capped at MAX_HANDOFF_ITEMS (6)
    open_errors: list[str]  # unresolved errors only, capped at 6
    verification: str  # capped at 160 chars
    worktree_id: str | None = None
    child_tokens_spent: int = 0  # tracked for billing/observability, omitted from parent JSON
```

### Real Rendered Handoff JSON (`audit_auth_routes`)

Actual output from `IsolatedSubagentRunner.run_subtasks_parallel(...)` on `fixtures/subagent_tasks.json`:

```json
{
  "task": "audit_auth_routes",
  "status": "ok",
  "summary": "Confirmed JWT expiry validation runs on all write endpoints; added missing clock skew guard.",
  "files_touched": [
    "src/auth/routes.py",
    "src/auth/middleware.py"
  ],
  "open_errors": [],
  "verification": "pytest tests/auth -q -> 42 passed",
  "worktree_id": "wt-auth-01"
}
```

Notice `child_tokens_spent` stays on the Python dataclass for observability logs, while `to_dict()` strips it from the JSON injected into parent context so even metadata cannot bloat the parent thread.

---

## 3. Code Walkthrough: Honest Baseline & Parallel Fan-Out

### 3.1 Removing the Strawman (`naive.py`)

In `v0.3.0`, [`primitives/04_subagent_isolation/naive.py`](../../primitives/04_subagent_isolation/naive.py) tracks real budget overflows without sabotaging its own cache prefix:

```python
def to_cache_parts(self) -> tuple[str, str]:
    """Return (static_prefix, dynamic_suffix) honestly without strawman mutations."""
    return self.parent_system_prompt, json_dumps_canonical(self.messages)


# Inside run_subtask:
if self._current_parent_tokens() > self.parent_token_budget:
    self._budget_overflows += 1
```

### 3.2 Concurrent Execution with Deterministic Merge Order (`hardened.py`)

Concurrently appending directly to `self.parent_messages` from worker threads would scramble message ordering across runs—breaking both reproducibility and KV-cache stability! Instead, `IsolatedSubagentRunner` separates **pure child execution** from **ordered parent merge**:

```python
def run_subtasks_parallel(
    self, subtasks: list[dict[str, Any]], max_workers: int = 3
) -> list[SubagentHandoff]:
    """Fan out isolated subtasks concurrently and merge handoffs in input order."""
    if not subtasks:
        return []
    workers = max(1, min(max_workers, len(subtasks)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        # executor.map preserves input order regardless of thread finish times!
        ordered_handoffs = list(executor.map(self._execute_child_subtask, subtasks))
    for handoff in ordered_handoffs:
        self._record_handoff(handoff)
    return ordered_handoffs
```

Because `executor.map` yields results in input order and `_execute_child_subtask` mutates zero shared parent state, parallel runs produce **byte-identical** `handoff_packets` and `parent_tokens` to sequential runs (`parallel_order_deterministic: true`).

---

## 4. Production `git worktree` Isolation Playbook

Subagent *message-stack* isolation prevents context pollution, while **`git worktree`** prevents *filesystem* collisions when two write-capable subagents run in parallel:

```bash
# 1. Create isolated worktree + branch per write-capable subagent
git worktree add -b agent/wt-auth-01 ../wt-auth-01 main
git worktree add -b agent/wt-db-02   ../wt-db-02   main

# 2. Each subagent works & runs tests strictly inside its own root
(cd ../wt-auth-01 && pytest tests/auth -q)
(cd ../wt-db-02   && pytest tests/db -q)

# 3. Parent reviews handoffs, cherry-picks/merges verified branches
git merge --no-ff agent/wt-auth-01
git merge --no-ff agent/wt-db-02

# 4. Always clean up worktrees and prune stale admin metadata
git worktree remove ../wt-auth-01
git worktree remove ../wt-db-02
git worktree prune
```

### Three Real-World `git worktree` Pitfalls

1. **Untracked `.env` / virtualenvs are not copied:** Symlink or provision read-only configs (never copy real production secrets into temporary worktrees) and avoid parallel `pip install` into a shared venv.
2. **Same branch cannot be checked out twice:** Always create a unique branch name (`agent/<worktree_id>`) per child.
3. **Crash recovery:** Wrap subagent execution in `try ... finally` or run a periodic `git worktree prune` on startup so crashed runs do not leak gigabytes of stale build artifacts.

---

## 5. Prompt-Cache TTL Economics for Subagents

Spawning a subagent is **not** free! Every child stack starts with its own cold system prompt and task context. In Claude Code, **subagents default to a `5m` prompt-cache TTL**, whereas main conversations on included Claude subscription usage use **`1h`** ([prompt caching docs](https://code.claude.com/docs/en/prompt-caching)).

Break-even heuristic:

```text
Delegate to a subagent WHEN:
  raw_exploration_tokens_kept_out × remaining_parent_turns  >  child_cold_start_tokens

Example (this repo's fixture):
  3 subtasks discard 4,128 raw tokens; if the parent runs 10 more turns,
  inline execution pays ~41,280 extra input tokens vs. ~638 tokens for 3 handoffs!
```

Also account for the **human review tax**: returning concise `files_touched` + `verification` makes merging parallel branches fast instead of forcing you to read three verbose narratives.

---

## 6. Measured Results (`v0.3.0`, Honest Comparison)

| Metric (3 subtasks, `budget=2,500`) | Naive (Single Thread) | Hardened (Isolated Parallel) | Delta |
| :--- | ---: | ---: | ---: |
| Parent context tokens | `5,232` | **`638`** | **-87.8%** |
| Parent message count | `40` | **`4`** | `-90.0%` |
| Budget overflows (`> 2,500` tok) | `2` | **`0`** | `-2` |
| Signal ratio (`signal / parent_tokens`) | `1.1%` | **`64.6%`** | `+63.5 pp` |
| Prefix invalidations (honest, no strawman) | `0` | `0` | `0` |
| Cache-prefix reuse ratio | `50.1%` | **`54.0%`** | `+3.9 pp` |
| Goal & constraint retention | `100%` | `100%` | — |
| Parallel merge order deterministic? | n/a | **`True`** | — |

---

## 7. Run It Yourself

```bash
python3 -c "from eval.runner import run_subagent_isolation_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**Expected output (excerpt):**

```json
{
  "subtasks": 3,
  "parent_token_budget": 2500,
  "raw_child_tokens": 4128,
  "parallel_order_deterministic": true,
  "naive": {
    "parent_tokens": 5232,
    "parent_message_count": 40,
    "budget_overflows": 2,
    "signal_ratio": 0.0109,
    "cache_prefix_reuse_ratio": 0.5006,
    "prefix_invalidations": 0,
    "goal_retention": 1.0
  },
  "hardened": {
    "parent_tokens": 638,
    "parent_message_count": 4,
    "handoff_count": 3,
    "budget_overflows": 0,
    "signal_ratio": 0.6458,
    "cache_prefix_reuse_ratio": 0.54,
    "prefix_invalidations": 0,
    "goal_retention": 1.0
  }
}
```

---

## 8. Try It Yourself (2-Minute Mini-Exercise)

Run a 500-line noisy subtask through `IsolatedSubagentRunner` and verify `len(runner.snapshot().parent_messages)` grows by only **1** bounded handoff packet:

```bash
python3 -c "from primitives import load_primitive; R=load_primitive('04_subagent_isolation','hardened').IsolatedSubagentRunner; r=R('sys','goal',['keep green']); b=len(r.snapshot().parent_messages); ho=r.run_subtask({'name':'big_scan','summary':'Found 1 bottleneck','steps':[{'role':'tool','content':f'grep row {i}'} for i in range(500)]}); s=r.snapshot(); print('msgs:', b, '->', len(s.parent_messages), 'parent_tok:', s.parent_tokens, 'child_tok_discarded:', ho.child_tokens_spent)"
```

<details>
<summary>Show expected output & takeaway</summary>

```text
msgs: 1 -> 2 parent_tok: 68 child_tok_discarded: 1500
```

All `1,500` tokens of raw grep output vanished into the ephemeral child stack. Only **1** compact handoff message (`68` total parent tokens including system prompt + goal!) entered the parent thread.

</details>

---

## 9. When NOT to Use Subagents

- **Tightly coupled sequential edits:** If step 2 depends on line-by-line nuance from step 1's diff, summarizing into 240 chars drops critical context.
- **Tiny single-file lookups:** Cold-starting a child stack costs more tokens than reading the 30-line file inline. Minimalist harnesses like [Pi](https://github.com/earendil-works/pi) deliberately omit built-in subagents for this exact reason.

---

## Reference Primitive

- Runnable comparison: [`primitives/04_subagent_isolation/`](../../primitives/04_subagent_isolation/) (`NaiveSingleThreadRunner` vs. `IsolatedSubagentRunner`).

## Takeaway Checklist

- [ ] Pass parent goal and hard constraints explicitly into every child stack.
- [ ] Enforce hard character/item caps on `SubagentHandoff` before injecting into parent history.
- [ ] Merge parallel `ThreadPoolExecutor` handoffs back in deterministic input order.
- [ ] Give every concurrent write-capable subagent its own `git worktree` and branch.
- [ ] Keep parent system prefix byte-identical across calls; evaluate real budget overflows & signal ratio honestly.

---
**Prev:** [← 03 — Context & Memory Engineering](03-context-and-memory-engineering.md) | **Next:** [05 — Control Loops, Retries & Budgets →](05-control-loops-retries-and-budgets.md)
