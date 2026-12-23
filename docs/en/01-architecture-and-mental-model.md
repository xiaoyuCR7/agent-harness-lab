English | [简体中文](../zh-CN/01-architecture-and-mental-model.md)

# 01 — Architecture & Mental Model

## Core Problem & Failure Mode

Engineering teams routinely attribute coding-agent failures to "the model isn't smart enough," when the real culprit is the surrounding harness. As documented in *The Scaffold Effect in Coding Agents* ([arXiv:2607.22585](https://arxiv.org/abs/2607.22585), Jun 2026), holding model weights fixed across three harnesses produced a **40× gap in tokens per solved task** while paired within-model pass rates stayed within **0–8 pp**.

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

## Lifecycle Events & Enforcement Points

Production late-2026 harnesses expose deterministic lifecycle hooks instead of relying on prompt wording alone:

| Lifecycle Hook | Primary Purpose | Example Production Pattern |
| :--- | :--- | :--- |
| `SessionStart` | Load frozen system prompt, pinned tools, workspace root | Keep volatile timestamps out of prefix |
| `PreToolUse` | Validate paths, classify commands, enforce budgets | Exit-code-style `deny` with actionable reason |
| `PostToolUse` | Redact secrets, bound oversized output, spill to disk | Return `spill_<hash>` handle + head/tail preview |
| `PreCompact` / `PreCompress` | Save durable anchors before history eviction | Snapshot constraints, modified files, open errors |
| `Stop` | Verify test gates / handoff contracts before exiting | Prevent premature "done" without verification |

## Late-2026 Product Landscape Synthesis

- **Claude Code**: Layer-ordered prompt caching, `tool_search` (`bm25`/`regex`) with `defer_loading: true`, 5m/1h TTLs.
- **OpenAI Codex CLI**: `AGENTS.md` instruction layer, shell-layer sandboxing, `10 KiB` / `256 lines` head/tail output cap.
- **Gemini CLI**: JSON stdin/stdout hook lifecycle with exit-code `2` blocking and dedicated `PreCompress` hook.
- **DeepSeek Harness (`dsh`)**: Cordis "everything is a plugin" spatiotemporal composability.
- **Cursor**: Spill-to-file for large MCP tool responses with explicit truncation markers.
- **OpenCode / Pi / Hermes Agent**: Portable skill directories, minimal composable cores, and held-out self-evolution checks.

## Reference Primitives

- Explore the repo layout in [`../../README.md`](../../README.md) and all six runnable ablations under [`../../primitives/`](../../primitives/).

## Practical Checklist

- [ ] Treat **Model + Harness** as the unit of evaluation, never model name alone.
- [ ] Keep mechanics (timeouts, truncation, permissions) in deterministic code, not system-prompt prose.
- [ ] Separate static prefix layers from dynamic per-turn suffixes from day one.
- [ ] Record structured lifecycle events so every turn can be replayed offline.

---
**Prev:** — | **Next:** [02 — Tool Design & Schema Loading →](02-tool-design-and-schema-loading.md)
