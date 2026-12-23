English | [简体中文](../zh-CN/03-context-and-memory-engineering.md)

# 03 — Context & Memory Engineering

## Core Problem & Failure Mode

Two silent bugs destroy long coding sessions:
1. **Constraint & error amnesia:** Sliding-window compaction evicts early user rules (`MUST NOT add dependencies`), modified file paths, and open unresolved errors.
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

## Prompt-Cache Hygiene Rules

- Keep `CLAUDE.md` / `AGENTS.md` / system prompts free of timestamps, random IDs, and current git branch lines.
- Append volatile turn metadata (`request_id`, wall-clock time) in the dynamic suffix.
- Compact between subtasks while the cache is warm rather than letting auto-compaction trigger mid-edit.

## Trade-offs: Compaction & Truncation

| Strategy | Recall of Early Rules | Context Size | Risk |
| :--- | :--- | :--- | :--- |
| Sliding-window tail only | Low (drops early turns) | Smallest | Silently violates constraints |
| Anchor-preserving checkpoint | High (re-hydrated every turn) | Slightly larger (+100–250 tokens) | Requires clean resolved-error filtering |
| Raw unbounded stdout | Full visibility | Huge (sparks compaction early) | Blows token budget |
| Head/tail + spill + cursor | Full via `read_page` | Bounded (~3–4 KB preview) | Extra read call for buried middle lines |

## Reference Primitives

- Compaction: [`primitives/01_context_compaction/`](../../primitives/01_context_compaction/)
- Output pagination: [`primitives/03_output_pagination/`](../../primitives/03_output_pagination/)

## Practical Checklist

- [ ] Fire a `PreCompact` hook before evicting history to persist raw state externally.
- [ ] Re-hydrate active skill IDs and unresolved errors after every compaction round.
- [ ] Never silently truncate tool outputs; always return `truncated`, byte/line counts, handle ID, and cursor.
- [ ] Retain both head (command invocation) and tail (exit code / failure summary).

---
**Prev:** [← 02 — Tool Design & Schema Loading](02-tool-design-and-schema-loading.md) | **Next:** [04 — Subagents, Async & Isolation →](04-subagents-async-and-isolation.md)
