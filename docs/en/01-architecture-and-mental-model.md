English | [简体中文](../zh-CN/01-architecture-and-mental-model.md)

# 01 — Architecture & Mental Model

> **Motto:** *Agency comes from the model; reliability, cost, and safety come from the harness.*

> **You'll learn:** The three nested loops of a coding agent, where deterministic hooks sit in the lifecycle, and how leading late-2026 harnesses differ.  
> **Symptom if skipped:** Blaming the model for failures actually caused by cache thrashing, silent log clipping, or prompt-only safety rules.

## Core Problem & Failure Mode

In *The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation* ([Vats & Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585), Jun 8, 2026), holding model weights fixed across 300 trials (3 harnesses × 2 models × 50 Terminal-Bench Pro tasks) produced a **40× gap in tokens per solved task** while paired within-model pass rates stayed within **0–8 pp**. In **Terminal-Bench 2.0** (Merrill et al., 2026, cited in the paper), Claude Opus 4.5 scored **52.1% vs. 57.8% (+5.7 pp)** while consuming **256.9M vs. 3.9M input tokens (65×)**.

## The Three Nested Loops

```text
+-----------------------------------------------------------------------+
| Meta Loop (Evaluation & Operations)                                   |
|  - Offline replay benchmarks, regression gates, failure taxonomy      |
|  +-----------------------------------------------------------------+  |
|  | Outer Loop (Task & Session Orchestration)                       |  |
|  |  - Subagents, git worktrees, budgets, checkpoints, compaction   |  |
|  |  +-----------------------------------------------------------+  |  |
|  |  | Inner Loop (Single Turn Execution)                        |  |  |
|  |  |  Prompt -> Model -> Tool Call -> Policy Gate -> Result    |  |  |
|  |  +-----------------------------------------------------------+  |  |
|  +-----------------------------------------------------------------+  |
+-----------------------------------------------------------------------+
```

- **Inner Loop:** One model call, tool policy check, execution, and bounded result formatting.
- **Outer Loop:** Multi-turn state — compaction, subagent delegation, retries, budgets, and git worktrees.
- **Meta Loop:** Measuring whether harness changes actually help via offline replay and production telemetry.

## Lifecycle Events & Enforcement Points

Production late-2026 harnesses expose deterministic lifecycle hooks instead of relying on prompt wording alone. Note that **exact hook names differ across products**:

| Concept | Claude Code | Gemini CLI ([docs](https://geminicli.com/docs/hooks/reference/)) | Primary Purpose |
| :--- | :--- | :--- | :--- |
| Session bootstrap | `SessionStart` | `SessionStart` | Load frozen system prompt, pinned tools, workspace root |
| Before tool execution | `PreToolUse` | `BeforeTool` | Validate paths, classify commands, enforce budgets (exit code `2` blocks in Gemini CLI) |
| After tool execution | `PostToolUse` | `AfterTool` | Redact secrets, bound oversized output, spill to disk |
| Before compaction | `PreCompact` | `PreCompress` *(advisory only)* | Snapshot constraints, modified files, open errors (cannot block compression in Gemini CLI) |
| Turn / session stop | `Stop` | `AfterAgent` / `SessionEnd` | Verify test gates and handoff contracts before exiting |

> **Doc note:** Gemini CLI's hook reference was updated Dec 9, 2026 (unpaid tier / Google One users migrated to Antigravity CLI on Jun 18, 2026).

## Late-2026 Product Landscape Synthesis

- **Claude Code** ([prompt caching](https://code.claude.com/docs/en/prompt-caching), [tool search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)): Layer-ordered prompt caching (`System prompt` → `Project context` → `Conversation`). TTL depends on billing bucket: **1h** for main conversations on Claude subscription included usage; **5m** default on API key, cloud provider, overage credits, and subagents.
- **OpenAI Codex CLI** ([`openai/codex#6426`](https://github.com/openai/codex/issues/6426)): `AGENTS.md` instruction layer, shell-layer sandboxing, and **256 lines OR 10 KiB** truncation cap (whichever hits first), keeping first 128 + last 128 lines.
- **Gemini CLI** ([hooks reference](https://geminicli.com/docs/hooks/reference/)): JSON stdin/stdout hooks with exit code `2` blocking (`stderr` sent as rejection reason) and asynchronous advisory-only `PreCompress`.
- **DeepSeek Harness (`dsh`)** ([GitHub](https://github.com/deepseek-ai/deepseek-harness)): Developer preview (`v0.3.0-rc.x`), TypeScript + **Cordis** ("Everything is a Plugin").
- **Cursor** ([staff post](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384), Aug 14, 2026): Large MCP tool responses are saved to a workspace file with a pointer; long descriptions get `... [truncated]`.
- **OpenCode / Active Skill Ledger** ([post](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html), Oct 17, 2026): Preserves a compact `<active_skills>` preamble across compaction checkpoints.
- **Pi** ([GitHub](https://github.com/earendil-works/pi)): Minimal extensible harness omitting built-in subagents, plan mode, and a built-in permission system (recommends external container/micro-VM isolation).
- **NousResearch/hermes-agent** ([GitHub](https://github.com/nousresearch/hermes-agent)): Companion `hermes-agent-self-evolution` toolkit evolves skills, tool descriptions, and prompts against held-out tasks.

## Run It Yourself

```bash
python3 -m eval.runner --output-dir results && cat results/benchmark_table.md | head -n 16
```

**Expected output (excerpt):**

```text
Wrote ablation reports to results
# Offline Deterministic Replay Benchmark
- **Version:** `0.2.0`
- **Mode:** `offline_deterministic_replay` (zero API calls, deterministic tokenizer)
```

## Try It Yourself (2-Minute Mini-Exercise)

Open [`results/benchmark_summary.json`](../../results/benchmark_summary.json) and list which two primitives eliminate the most `prefix_invalidations` (`19 → 0` and `2 → 0`). Then check which single primitive intentionally increases a metric (`final_tokens: 968 → 1149`) to buy reliability.

## When NOT to Over-Engineer the Harness

For a one-shot script, a single-turn Q&A helper, or a fixed 2-tool workflow, heavy orchestration (subagents, `tool_search`, multi-round compaction) adds complexity without meaningful savings. Add primitives only when measurements show context bloat, cache churn, or loop failures.

## Takeaway Checklist

- [ ] Treat **Model + Harness** as the unit of evaluation, never the model name alone.
- [ ] Keep mechanics (timeouts, truncation, permissions) in deterministic code, not system-prompt prose.
- [ ] Separate static prefix layers from dynamic per-turn suffixes from day one.
- [ ] Record structured lifecycle events so every turn can be replayed offline.

---
**Home:** [README](../../README.md) | **Next:** [02 — Tool Design & Schema Loading →](02-tool-design-and-schema-loading.md)
