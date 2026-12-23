English | [简体中文](../zh-CN/05-control-loops-retries-and-budgets.md)

# 05 — Control Loops, Retries & Budgets

> **Motto:** *Fail twice identically, pause with backoff, and force a strategy pivot.*

> **You'll learn:** How canonical JSON argument fingerprinting catches doom loops even when key ordering changes (`7 → 1` wasted calls), how to combine four orthogonal budgets, why file edits MUST reset failure counters, and how to log append-only JSONL cassettes for deterministic replay/resume/fork.  
> **Symptom if skipped:** An agent re-runs `run_pytest` 9 times with slightly reordered JSON keys until wall-clock time or API billing hits zero.

---

## 1. Anatomy of a Coding-Agent Doom Loop

Why do simple `seen.add((tool, str(args)))` guards miss real loops in production? Because LLMs serialize functionally identical tool calls with harmlessly reordered JSON keys across turns:

```text
Turn 2: run_pytest {"timeout": 5, "target": "tests/test_flaky.py"}  -> TimeoutError
Turn 3: run_pytest {"target": "tests/test_flaky.py", "timeout": 5}  -> TimeoutError  (different str(args)!)
Turn 4: run_pytest {"timeout": 5, "target": "tests/test_flaky.py"}  -> TimeoutError
...
Turn 10: still retrying the exact same failing call!
```

In `fixtures/loop_trace.json`, `NaiveRetryLoop` executes all **11** events, burning **7 wasted duplicate calls** (`399` wasted tokens) before finally stumbling across a `timeout: 30` recovery event.

```text
Tool Call (tool, args)
   |
   v
Canonical Fingerprint: sha256(tool + ":" + json.dumps(args, sort_keys=True, separators=(",", ":")))[:16]
   |
   +--> failure_counts[fp] >= max_identical_failures? ---> CIRCUIT OPEN (block + pivot hint)
   +--> cumulative_tokens + step_tokens > budget?     ---> HARD STOP (summarize + ask user)
   |
   v
Execute -> On Error: increment count, compute bounded exp backoff, emit recovery hint
        -> On Workspace File Edit: reset test failure_counts!
```

---

## 2. Code Walkthrough: `naive.py` vs. `hardened.py`

Compare [`primitives/05_loop_breaker/naive.py`](../../primitives/05_loop_breaker/naive.py) against [`hardened.py`](../../primitives/05_loop_breaker/hardened.py).

### 2.1 Canonical Fingerprinting

```python
# naive.py: Python dict repr changes when key order differs!
args_str = str(event.get("args", {}))
key = (tool, args_str)


# hardened.py: key-order- and whitespace-invariant SHA-256 fingerprint
def canonical_call_fingerprint(tool: str, args: dict[str, Any]) -> str:
    """Compute a deterministic fingerprint insensitive to dict key ordering."""
    payload = f"{tool}:{json_dumps_canonical(args)}"
    return sha256_prefix(payload, length=16)
```

Both `{"timeout": 5, "target": "tests/test_flaky.py"}` and `{"target": "tests/test_flaky.py", "timeout": 5}` collapse to the exact same digest `3d94966e...`.

### 2.2 Circuit Breaker, Backoff & Recovery Hint Injection

On each incoming call, `LoopBreaker.run_trace()` checks **identical failure limits** and **cumulative token budget** *before* executing the tool:

```python
if failure_counts[fp] >= self.max_identical_failures:
    stopped = True
    stop_reason = f"circuit_open:identical_failure_limit:{tool}"
    hints.append(
        f"Blocked repeated failing call to '{tool}' (fp={fp[:8]}). "
        "Inspect previous error output, change arguments, or pivot to another tool."
    )
    break

if cumulative_tokens + step_tokens > self.token_budget:
    stopped = True
    stop_reason = "circuit_open:token_budget_exceeded"
    hints.append(...)
    break
```

Bounded exponential backoff prevents hammering flaky services:

```python
def _compute_backoff(self, repeat_count: int) -> float:
    return min(self.max_backoff_sec, self.base_backoff_sec * (2 ** max(0, repeat_count - 1)))
```

With `base_backoff_sec=0.5`, `max_backoff_sec=8.0`, failures 1 and 2 produce `[0.5, 1.0]`. Adding a small random jitter (`±20%`) in live network clients avoids thundering-herd retries across parallel subagents.

### 2.3 Real Rendered `LoopBreaker` Output

Actual `hardened` output from `run_loop_breaker_ablation()` on `fixtures/loop_trace.json`:

```json
{
  "total_calls": 3,
  "failed_calls": 2,
  "wasted_calls": 1,
  "wasted_tokens": 57,
  "stopped_by_breaker": true,
  "stop_reason": "circuit_open:identical_failure_limit:run_pytest",
  "backoff_schedule_sec": [0.5, 1.0],
  "recovery_hints": [
    "Repeated error detected for 'run_pytest' (2x). Next identical attempt will be blocked.",
    "Blocked repeated failing call to 'run_pytest' (fp=3d94966e). Inspect previous error output, change arguments, or pivot to another tool."
  ]
}
```

Notice the **first hint fires softly** at failure #2 ("Next identical attempt will be blocked") so a live model gets one chance to change `timeout=5` to `timeout=30` before the hard block fires at attempt #3.

---

## 3. Four Orthogonal Budget Dimensions

A single `max_turns=25` cap fails in both directions: too loose for tight doom loops (burns $5 before turn 25), and too strict for legitimate large refactors. Enforce **four orthogonal dimensions**:

| Budget Dimension | Example Threshold | What It Catches | Stop Action |
| :--- | :--- | :--- | :--- |
| **1. Identical-failure limit** | `max_identical_failures=2` | Stuck repeating same broken call | Block call, inject pivot hint |
| **2. Cumulative token cap** | `token_budget=2_000` (per task) | Slowly ballooning expensive exploration | Summarize progress, ask user |
| **3. Wall-clock timeout** | `30s` / tool, `15m` / session | Hung builds, deadlocked tests, slow HTTP | Kill subprocess, return partial log |
| **4. No-action turn ratio** | Alert if `> 40%` of turns | Pure narration/wait loops ([arXiv:2607.22585](https://arxiv.org/abs/2607.22585)) | Force concrete tool call or halt |

From *The Scaffold Effect in Coding Agents* ([arXiv:2607.22585](https://arxiv.org/abs/2607.22585)), a **no-action turn** is a turn where the agent neither edits a file nor issues a new command—it is both a token tax and a human wait tax.

---

## 4. The Critical Reset-on-File-Edit Pattern

Suppose the agent runs `run_pytest(target="tests/test_billing.py")`, gets `FAILED`, edits `src/billing/store.py` to fix the bug, and immediately re-runs `run_pytest(target="tests/test_billing.py")`. A naive global circuit breaker would **block the valid verification run**!

Look at how [`examples/mini_harness_agent.py`](../../examples/mini_harness_agent.py) handles cross-primitive coupling:

```python
def record_file_edit(self, rel_path: str) -> None:
    """Reset cached test-failure counters whenever workspace code changes."""
    self.loop_breaker.reset_failure_counts()
    self.messages.append(
        {
            "id": f"edit_{len(self.messages)}",
            "role": "assistant",
            "files_modified": [rel_path],
            "content": f"Patched {rel_path}; resetting test loop failure counters.",
        }
    )
```

In production, keep two buckets:
- **Edit-invalidated tools** (`pytest`, `mypy`, `ruff`, `build`): clear counts when any relevant file changes.
- **External flaky/network tools** (`curl`, `http_get`, DB ping): do *not* reset on local file edits; govern them with backoff + timeout budgets instead.

---

## 5. Deterministic Replay, Resume & Fork (JSONL Cassette Schema)

Record every turn envelope to an append-only `.jsonl` cassette so failures can be replayed offline with zero API calls:

```json
{"turn":1,"tool":"fs_read_file","fp":"a91c4e21b70d33f1","args":{"path":"src/service.py"},"status":"ok","output_handle":null,"tokens":18}
{"turn":2,"tool":"run_pytest","fp":"3d94966e0a2f8b14","args":{"target":"tests/test_flaky.py","timeout":5},"status":"error","output_handle":"spill_aef24ec6440d","tokens":57}
{"turn":3,"tool":"edit_file","fp":"f02c91a3d8417e55","args":{"path":"src/service.py"},"status":"ok","reset_breakers":true,"tokens":42}
```

This single append-only log unlocks three high-leverage workflows:

- **Replay:** Feed historical `output_handle` responses into a new harness PR to verify fewer wasted calls before touching live APIs.
- **Resume:** After a rate limit or crash, reload the last verified checkpoint and continue from turn `k + 1`.
- **Fork:** Branch cleanly from turn `k` to A/B test `max_identical_failures=2` vs. `3` on the exact same trajectory state.

---

## 6. Run It Yourself

```bash
python3 -c "from eval.runner import run_loop_breaker_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**Expected output (excerpt):**

```json
{
  "events": 11,
  "naive": {
    "total_calls": 11,
    "failed_calls": 9,
    "wasted_calls": 7,
    "wasted_tokens": 399,
    "stopped_by_breaker": false,
    "recovered": true
  },
  "hardened": {
    "total_calls": 3,
    "failed_calls": 2,
    "wasted_calls": 1,
    "wasted_tokens": 57,
    "stopped_by_breaker": true,
    "stop_reason": "circuit_open:identical_failure_limit:run_pytest",
    "backoff_schedule_sec": [
      0.5,
      1.0
    ]
  }
}
```

---

## 7. Try It Yourself (2-Minute Mini-Exercise)

Compare `max_identical_failures=2` vs. `3` against `fixtures/loop_trace.json` in one command and inspect the exact backoff schedule and wasted calls:

```bash
python3 -c "import json; from fixtures.generate_fixtures import ensure_fixtures; from primitives import load_primitive; ensure_fixtures(); ev=json.load(open('fixtures/loop_trace.json'))['events']; B=load_primitive('05_loop_breaker','hardened').LoopBreaker; r2=B(max_identical_failures=2,token_budget=2000,base_backoff_sec=0.25,max_backoff_sec=4.0).run_trace(ev); r3=B(max_identical_failures=3,token_budget=2000,base_backoff_sec=0.25,max_backoff_sec=4.0).run_trace(ev); print('lim=2:', r2.wasted_calls, r2.backoff_schedule_sec); print('lim=3:', r3.wasted_calls, r3.backoff_schedule_sec)"
```

<details>
<summary>Show expected output & takeaway</summary>

```text
lim=2: 1 [0.25, 0.5]
lim=3: 2 [0.25, 0.5, 1.0]
```

Raising `max_identical_failures` from `2` to `3` doubles wasted calls (`1 → 2`) and adds one more exponential sleep step (`1.0s`). Notice how small parameter shifts directly trade flaky-tolerance against latency and token burn.

</details>

---

## 8. When NOT to Trip the Breaker Aggressively

- **Legitimate read-only polling** (waiting for CI checks, container health, or background subagents) intentionally repeats identical arguments. Exempt polling tools or put them on a wall-clock deadline instead.
- **Transient HTTP `429`/`503` responses:** Retry with `Retry-After` backoff instead of treating rate limits as logic errors.
- **Notice the honest replay caveat:** In `fixtures/loop_trace.json`, `naive.recovered` is `True` only because event #11 happens to be `timeout=30`. In real sessions, an interrupted `hardened` loop relies on the live model *reading* the recovery hint and pivoting to `timeout=30`—offline replay proves the breaker fires, not that a model obeys it.

---

## Reference Primitive

- Runnable comparison: [`primitives/05_loop_breaker/`](../../primitives/05_loop_breaker/) (`NaiveRetryLoop` vs. `LoopBreaker`, `canonical_call_fingerprint`).

## Takeaway Checklist

- [ ] Canonicalize JSON arguments (`sort_keys=True`) before hashing for duplicate detection.
- [ ] Track all four orthogonal budgets: identical failures, tokens, wall-clock, and no-action turns.
- [ ] Reset test/lint failure counters whenever workspace source files are edited.
- [ ] Emit a soft warning hint *before* the hard circuit-open block.
- [ ] Persist append-only JSONL cassettes with `fp`, `output_handle`, and `stop_reason` for replay/resume/fork.

---
**Prev:** [← 04 — Subagents, Async & Isolation](04-subagents-async-and-isolation.md) | **Next:** [06 — Security, Permissions & Sandboxing →](06-security-permissions-and-sandboxing.md)
