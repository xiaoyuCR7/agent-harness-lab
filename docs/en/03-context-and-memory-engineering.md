English | [简体中文](../zh-CN/03-context-and-memory-engineering.md)

# 03 — Context & Memory Engineering

## Core Problem & Failure Mode

Two silent bugs destroy long coding sessions:
1. **Constraint & error amnesia:** Sliding-window compaction evicts early user rules (`MUST NOT add dependencies`), modified file paths, open unresolved errors, and active skills.
2. **Silent output truncation:** Dumping 60 KB build logs blows up context; conversely, silent `str(out)[:10240]` slicing drops the closing `FAILED` summary without warning the model.

## Architecture: Anchor-Preserving Compaction + Spill-to-Disk

```text
Evicted Turns ---> [PreCompact Hook] ---> [Extract Anchors]
                                            |- constraints
                                            |- files_modified
                                            |- open_errors (unresolved only)
                                            |- active_skills
                                                  |
[Frozen System Prefix] + [<compaction_checkpoint>] + [Recent N Raw Turns]

Large Tool Output (> 10 KiB or > 256 lines)
  |-- Full raw output ---> disk: spill_<hash>.log
  |-- Bounded preview ---> [head 20 lines] ... [truncated + handle + cursor] ... [tail 25 lines]
```

> **Real-world benchmark grounding:** OpenAI Codex CLI enforces **256 lines OR 10 KiB** (whichever hits first), keeping the first 128 + last 128 lines ([`openai/codex#6426`](https://github.com/openai/codex/issues/6426)). Cursor saves oversized MCP tool responses to a workspace file with a pointer and marks truncated descriptions with `... [truncated]` ([forum post](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)). Sam Saccone's Active Skill Ledger pattern keeps a compact `<active_skills>` preamble across compaction checkpoints ([post](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)).

## Prompt-Cache Hygiene Rules

- Keep `CLAUDE.md` / `AGENTS.md` / system prompts free of timestamps, random IDs, and current git branch lines.
- Append volatile turn metadata (`request_id`, wall-clock time) in the dynamic suffix.
- Compact between subtasks while the cache is warm: in Claude Code, `/compact` replaces history (invalidating the conversation layer, though while warm the summarization call reads the cached prefix), while `/rewind` truncates back to an already-cached prefix ([prompt caching docs](https://code.claude.com/docs/en/prompt-caching)).
- Remember hook semantics differ: Gemini CLI's `PreCompress` is **advisory only** (cannot block/modify compression or inject `additionalContext`; [hooks docs](https://geminicli.com/docs/hooks/reference/)).

## Trade-offs: Compaction & Truncation

| Strategy | Recall of Early Rules | Context Size | Risk |
| :--- | :--- | :--- | :--- |
| Sliding-window tail only | Low (`10.0%` in our bench) | Smallest (`968` tok) | Silently violates constraints |
| Anchor-preserving checkpoint | High (`100.0%` in our bench) | Slightly larger (`1,149` tok, `+181`) | Needs resolved-error filtering |
| Raw unbounded stdout | Full visibility | Huge (`22,279` tok) | Triggers compaction prematurely |
| Head/tail + spill + cursor | Full via `read_page` | Bounded (`2,765` tok, `-87.6%`) | Extra read call for middle lines |

## When NOT to Use These Strategies

- **Avoid aggressive compaction** during short sessions (< 50% of context budget): every compaction risks losing nuance.
- **Avoid spill-to-disk** when the caller has no persistent filesystem or cannot call `read_page` (e.g., stateless single-shot webhooks) — instead return an explicit truncated summary with a hard cap.

## Reference Primitives

- Compaction: [`primitives/01_context_compaction/`](../../primitives/01_context_compaction/) (`NaiveCompactor` vs. `HardenedCompactor`)
- Output pagination: [`primitives/03_output_pagination/`](../../primitives/03_output_pagination/) (`NaiveOutputHandler` vs. `HardenedOutputHandler`)

## Practical Checklist

- [ ] Fire a `PreCompact` hook before evicting history to persist raw state externally.
- [ ] Re-hydrate active skill IDs and unresolved errors after every compaction round.
- [ ] Never silently truncate tool outputs; always return `truncated`, byte/line counts, handle ID, and cursor.
- [ ] Retain both head (command invocation) and tail (exit code / failure summary).

---
**Prev:** [← 02 — Tool Design & Schema Loading](02-tool-design-and-schema-loading.md) | **Next:** [04 — Subagents, Async & Isolation →](04-subagents-async-and-isolation.md)
