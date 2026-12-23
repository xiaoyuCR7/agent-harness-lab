English | [简体中文](../zh-CN/01-architecture-and-mental-model.md)

# 01 — Architecture & Mental Model

> **Motto:** *Agency comes from the model; reliability, cost, and safety come from the harness.*

> **You'll learn:** How the three nested loops separate model reasoning from deterministic infrastructure, how KV-cache prompt zones align byte-for-byte, how all six primitives wire into [`examples/mini_harness_agent.py`](../../examples/mini_harness_agent.py), and how leading late-2026 coding harnesses make different trade-offs.  
> **Symptom if skipped:** Blaming the model for "forgetting instructions", "getting stuck in loops", or "burning 40× too many tokens" when the real culprit is cache thrashing, silent log clipping, or prompt-only safety rules.

![Agent Harness Architecture — The Three Nested Loops](../../assets/harness_architecture.svg)

---

## 1. Why the Harness Is a First-Class Engineering Variable

A coding agent is never just a model checkpoint. The same weights wrapped in two different scaffolds behave like completely different products in cost, latency, and reliability.

In *The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation* ([Naman Vats & Oleg Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585), Jun 8, 2026; [HTML](https://arxiv.org/html/2607.22585v1)):

- Across **300 controlled trials** (3 open-source harnesses × 2 models × 50 Terminal-Bench Pro tasks), **tokens per solved task varied up to 40×** while paired within-model pass-rate differences stayed within **0–8 pp**.
- Failure modes clustered by **harness**, not by model: one harness repeatedly stalled on reasoning turns, another hit verification/max-turn caps, and a third drifted into idle wait loops.
- The paper also cites **Terminal-Bench 2.0** (Merrill et al., 2026), where Claude Opus 4.5 scored **52.1% vs. 57.8% (+5.7 pp)** while consuming **256.9M vs. 3.9M input tokens (65×)**.

That empirical gap explains why leaderboard tables listing only a model name are incomplete. A production system is always evaluated as the pair:

```text
System Quality = f(Model Weights, Harness Mechanics, Task Distribution, Budget Policy)
```

Notice the engineering lever this gives you: swapping from one frontier model to another moves pass rate marginally and increases per-token pricing, whereas fixing cache hygiene, log truncation, retry guards, and subagent isolation cuts token waste by **5×–10×** on the exact same model weights.

---

## 2. The Three Nested Loops

Every mature coding-agent runtime can be decomposed into three nested control loops, each with its own state lifetime and failure signature:

```text
+---------------------------------------------------------------------------+
| Meta Loop (Evaluation, Telemetry & Release Gates)                         |
|  - Offline replay cassettes (fixtures/), regression CI, cost dashboards   |
|  +---------------------------------------------------------------------+  |
|  | Outer Loop (Task & Session Orchestration)                           |  |
|  |  - [01] Anchor-preserving compaction & PreCompact hooks             |  |
|  |  - [04] Isolated parallel subagent stacks + git worktree isolation  |  |
|  |  - [05] LoopBreaker fingerprints, backoff, budgets & reset-on-edit  |  |
|  |  +---------------------------------------------------------------+  |  |
|  |  | Inner Loop (Single Turn Execution)                            |  |  |
|  |  |  [02] Frozen prefix + deferred tool_search                    |  |  |
|  |  |    -> Model call -> [06] PreToolUse gate (shlex argv + path)  |  |  |
|  |  |    -> Tool exec (OS sandbox) -> [03] Spill + [06] Redact      |  |  |
|  |  +---------------------------------------------------------------+  |  |
|  +---------------------------------------------------------------------+  |
+---------------------------------------------------------------------------+
```

### Failure Attribution Matrix: Where Does Each Bug Live?

Before rewriting a system prompt, localize the failure to the right loop:

| Observed Symptom | Wrong Diagnosis | Actual Layer | Deterministic Fix |
| :--- | :--- | :--- | :--- |
| Agent forgets "no new deps" at turn 18 | "Model loses instruction following" | Outer Loop (`01`) | Structured `<compaction_checkpoint>` re-hydration |
| Every turn pays 10K tokens for unused tools | "Provider pricing is too high" | Inner Loop (`02`) | Deferred `tool_search` + small pinned core |
| Agent insists tests passed after crash | "Model hallucinated success" | Inner Loop (`03`) | Head/tail preview + explicit truncation marker |
| Parent thread hits context limit after 3 scans | "Need a 1M context model" | Outer Loop (`04`) | Isolated child stacks + bounded handoff JSON |
| Same `pytest` fails 9 times in a row | "Model is stubborn" | Outer Loop (`05`) | Canonical JSON hash + circuit breaker + edit reset |
| Indirect prompt injection runs `cat /etc/shadow` | "Add stronger `NEVER` in prompt" | Inner Loop (`06`) | `shlex` argv gate + OS sandbox + secret redaction |
| Latency/bill doubled after "small prompt tweak" | "Provider got slower today" | Meta Loop (`eval/`) | Offline deterministic replay diff in CI |

---

## 3. Prompt Layout & Byte-Level KV-Cache Zones

Prompt caching only reuses KV attention state while the **beginning** of consecutive requests is byte-identical. A single changed byte near the top—such as a wall-clock timestamp, request ID, or unsorted JSON tool dict—invalidates everything after it.

```text
+------------------------------------------------------------------+
| Zone 1: Frozen System Prompt & Repo Rules (CLAUDE.md / AGENTS.md)|  <- Rarely changes
+------------------------------------------------------------------+
| Zone 2: Pinned Core Tool Schemas (tool_search + 3-5 hot tools)   |  <- Canonical sort_keys=True
+------------------------------------------------------------------+
| Zone 3: Conversation History & Append-Only Tool References       |  <- Grows monotonically
|         (discovered tool schemas + subagent_handoff JSON)        |
+------------------------------------------------------------------+
| Zone 4: Volatile Turn Tail (timestamp, request_id, git status)   |  <- Changes every turn
+------------------------------------------------------------------+
         Cache boundary: mutations in Zone 1/2 break Zones 1-4!
```

Compare how `primitives/01_context_compaction/naive.py` violates this rule versus `hardened.py`:

```python
# Naive (breaks cache on every turn — volatile metadata prepended at top)
header = f"[{meta_line}]\n{self.system_prompt}"

# Hardened (static prefix stays byte-identical; volatile metadata moves to tail)
dynamic_tail_messages = list(messages)
if turn_metadata:
    meta_line = " | ".join(f"{k}={v}" for k, v in sorted(turn_metadata.items()))
    dynamic_tail_messages.append({"role": "system_note", "content": f"[meta] {meta_line}"})
```

In our deterministic `v0.3.0` replay (`fixtures/refactoring_session.json`), moving metadata from Zone 1 to Zone 4 eliminates all **19** prefix invalidations (`19 → 0`) and lifts prefix reuse from **1.1% → 33.9%**.

---

## 4. Lifecycle Events & Cross-Product Hook Mapping

Production harnesses expose deterministic lifecycle hooks so enforcement runs in code rather than prompt prose. Hook names and blocking semantics vary across products:

| Lifecycle Moment | Claude Code | Gemini CLI ([ref](https://geminicli.com/docs/hooks/reference/)) | Deterministic Responsibility |
| :--- | :--- | :--- | :--- |
| Session bootstrap | `SessionStart` | `SessionStart` | Freeze system prompt, pinned tools, workspace root |
| Before tool call | `PreToolUse` | `BeforeTool` | Path boundary, `shlex` argv gate, loop breaker (exit code `2` blocks in Gemini CLI) |
| After tool call | `PostToolUse` | `AfterTool` | Secret redaction, head/tail bounding, spill-to-disk handle |
| Before compaction | `PreCompact` | `PreCompress` *(advisory only)* | Persist raw transcript and extract anchors (cannot block compression in Gemini CLI) |
| Turn / session stop | `Stop` | `AfterAgent` / `SessionEnd` | Verify test gates, handoff schemas, and audit logs |

> **Doc note:** Gemini CLI's hook reference was updated Dec 9, 2026 (unpaid tier / Google One users migrated to Antigravity CLI on Jun 18, 2026). Always verify blocking semantics per harness rather than assuming `PreCompress` can veto eviction.

---

## 5. Walking Through All 6 Primitives Wired Together

Open [`examples/mini_harness_agent.py`](../../examples/mini_harness_agent.py). Unlike isolated toy snippets, `MiniHarnessAgent` wires every primitive into a single billing-idempotency bugfix loop:

```python
class MiniHarnessAgent:
    def __init__(self, workspace_root: Path | str, spill_dir: Path | str) -> None:
        self.compactor = c_mod.HardenedCompactor(SYSTEM_PROMPT, token_budget=600, keep_last_n=4)
        self.registry = t_mod.HardenedToolRegistry(
            tools=catalog, pinned_names={"fs_read_file"}, default_limit=3
        )
        self.output_handler = o_mod.HardenedOutputHandler(spill_dir=spill_dir)
        self.subagent_runner = s_mod.IsolatedSubagentRunner(...)
        self.loop_breaker = l_mod.LoopBreaker(max_identical_failures=2, token_budget=2_000)
        self.sandbox = p_mod.PermissionSandbox(workspace_root=self.workspace_root)
```

Three subtle integration details make the whole system behave like a real runtime instead of six disconnected demos:

1. **Cross-primitive state coupling (`05` + file edits):** `agent.record_file_edit("src/billing/store.py")` calls `self.loop_breaker.reset_failure_counts()` so a valid post-patch `pytest` re-run is never blocked by the circuit breaker while preserving cumulative token budget.
2. **Spill handle inside compaction (`03` + `01`):** Only the bounded preview (carrying `handle=spill_aef24ec6440d` and `next_cursor=MjA`) enters history, preventing one 27 KB test log from forcing premature eviction of user constraints.
3. **Redaction before model sight (`06` + `01`):** Secret redaction (`OPENAI_API_KEY=[REDACTED_SECRET]`) executes *before* tool output is appended to `h_messages`, ensuring leaked credentials never enter history or compaction checkpoints.

---

## 6. Late-2026 Product Landscape Matrix

Every engineering decision in this repo maps directly to documented production choices (verified late-2026 sources):

| System | Notable Harness Architecture | Key Verified Detail |
| :--- | :--- | :--- |
| **Claude Code** | Layer-ordered prompt cache + deferred Tool Search | Subscription main chat: `1h` cache TTL; API/cloud/overage & subagents: `5m` default ([caching docs](https://code.claude.com/docs/en/prompt-caching)) |
| **Anthropic Tool Search** | `defer_loading: true` (`bm25` / `regex`) | Deferred tools leave the *context window*, not the HTTP payload ([tool search docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)) |
| **OpenAI Codex CLI** | `AGENTS.md` + shell sandbox + bounded stdout | Truncates at **256 lines or 10 KiB** (whichever hits first), head 128 + tail 128 ([`openai/codex#6426`](https://github.com/openai/codex/issues/6426)) |
| **Gemini CLI** | Stdin/stdout JSON hook lifecycle | Exit code `2` blocks `BeforeTool`; `PreCompress` is async advisory-only ([hooks ref](https://geminicli.com/docs/hooks/reference/)) |
| **Cursor** | Workspace spill-to-file for large MCP responses | Saves oversized responses to disk and marks descriptions `... [truncated]` ([forum post](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)) |
| **OpenCode** | Active Skill Ledger pattern | Re-hydrates `<active_skills>` preamble across compaction checkpoints ([post](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)) |
| **DeepSeek Harness (`dsh`)** | Plugin-first runtime (`v0.3.0-rc.x`) | TypeScript + Cordis ("Everything is a Plugin") ([GitHub](https://github.com/deepseek-ai/deepseek-harness)) |
| **Pi** | Minimal extensible core | Deliberately omits built-in subagents, plan mode, and permission system; recommends external container/micro-VM isolation ([GitHub](https://github.com/earendil-works/pi)) |
| **Hermes Agent** | Self-improving evaluation loop | Companion `hermes-agent-self-evolution` evaluates skill/prompt edits on held-out sets ([GitHub](https://github.com/nousresearch/hermes-agent)) |

---

## 6.5 Quick Decision Tree: Which Primitive Do I Add First?

```text
Start with the simplest loop (Model + 2-3 typed tools + shell=False)
  |-- Tool schemas > 2,000 tok/turn?        --> Add [02] Deferred tool_search
  |-- Tool output ever > 256 lines / 10 KB? --> Add [03] Spill + head/tail preview
  |-- Session drops early rules after trim? --> Add [01] Structured checkpoint
  |-- Noisy read-only scans bloat parent?   --> Add [04] Isolated child + handoff
  |-- Agent retries same failing call 3x+?  --> Add [05] Canonical hash breaker
  |-- Agent executes untrusted repos/PRs?   --> Add [06] shlex gate + Docker/bwrap
```

Measure one change at a time with `make bench` so you know which primitive actually moved your bottleneck.

---

## 7. Run It Yourself

Run the integrated 6-primitive terminal demo right now (zero API keys, stdlib only):

```bash
python3 examples/mini_harness_agent.py --compare --no-color
```

**Actual output (excerpt):**

```text
=== Agent Harness Lab v0.3.0 — Integrated 6-Primitive Demo (Offline) ===
Scenario: billing idempotency bugfix (0 API calls, stdlib only)

Check                                     Naive           Hardened
------------------------------------------------------------------
01 Constraint recall                       0.0%             100.0%
02 Turn schema tokens                    10,117              1,219
03 Log preview tokens                     3,784              1,130
03 Tail FAILED visible                    False               True
04 Parent subtask tokens                  1,771                283
05 Edit resets loop guard      n/a (blind loop)               True
06 Unsafe calls blocked                     0/2                2/2
06 Leaked secrets                             1                  0
```

You can also run `make bench` to regenerate `results/` and print the 6-primitive ablation summary table directly to your terminal.

---

## 8. Try It Yourself (2-Minute Mini-Exercise)

Run this one-liner to inspect which single primitive intentionally increases a token metric to buy reliability, and verify the exact `v0.3.0` honest limits for `04` and `06`:

```bash
python3 -c "import json; d=json.load(open('results/benchmark_summary.json'))['primitives']; print('01_delta_tok:', d['01_context_compaction']['hardened']['final_tokens']-d['01_context_compaction']['naive']['final_tokens'], '04_inval:', d['04_subagent_isolation']['naive']['prefix_invalidations'], '->', d['04_subagent_isolation']['hardened']['prefix_invalidations'], '06_os_only:', d['06_permission_sandbox']['hardened']['os_sandbox_required_caught'], '/', d['06_permission_sandbox']['hardened']['os_sandbox_required_total'])"
```

<details>
<summary>Show expected output & takeaway</summary>

```text
01_delta_tok: 181 04_inval: 0 -> 0 06_os_only: 0 / 1
```

- `01` spends `+181` predictable tokens (`773 → 954`) on `<compaction_checkpoint>` instead of silently dropping rules (`10.0% → 100.0%` recall).
- `04` reports `0 -> 0` prefix invalidations honestly (no strawman `[turns=N]` mutation in `naive.py`); the real win is shrinking parent tokens `5,232 → 638` and eliminating `2` budget overflows at `2,500` tokens.
- `06` blocks `9/9` command-layer unsafe calls while openly showing `0/1` OS-only threats caught by a string/argv gate alone.

</details>

---

## 9. When NOT to Over-Engineer the Harness

Simple tasks should stay simple. Skip subagents, deferred `tool_search`, and multi-round compaction for:

- One-shot CLI scripts or single-turn Q&A tools with 1–3 fixed read-only tools.
- Short workflows finishing well under 50% of the context window.
- Deterministic pipelines where Python code already controls every branch (use plain functions, not an agent loop).

Add a primitive **only** when your offline replay or trace logs reveal its specific failure mode (context bloat, cache churn, tail loss, doom loop, or boundary violation).

---

## Takeaway Checklist

- [ ] Evaluate **Model + Harness** together, never model name in isolation.
- [ ] Localize bugs to Inner, Outer, or Meta Loop before rewriting system prompts.
- [ ] Keep Zones 1–2 strictly immutable and byte-canonical; move volatile metadata to Zone 4.
- [ ] Enforce mechanics (timeouts, bounds, approvals, redaction) in deterministic code hooks.
- [ ] Track honest trade-offs (e.g., `+181` checkpoint tokens, `0/1` OS-only threats left to containers).

---
**Home:** [README](../../README.md) | **Next:** [02 — Tool Design & Schema Loading →](02-tool-design-and-schema-loading.md)
