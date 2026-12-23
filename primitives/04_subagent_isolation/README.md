English | [简体中文](README.zh-CN.md)

# Primitive 04 — Subagent Context Isolation

Compares **monolithic single-thread transcript accumulation** (`naive.py`) against **isolated child message stacks returning bounded structured handoff packets** (`hardened.py`).

## Why It Matters

When exploratory grep dumps, dead-end debugging branches, and parallel subtask logs share the parent transcript, parent context balloons quickly and every downstream turn pays to re-read noise.

## What `hardened.py` Changes

1. **Isolated child stacks:** Each subtask runs inside an ephemeral message list discarded after completion.
2. **Bounded handoff contract:** Only a schema-validated `SubagentHandoff` (`task`, `status`, `summary`, `files_touched`, `open_errors`, `verification`, optional `worktree_id`) enters the parent context.
3. **Frozen parent prefix:** Parent system prefix never changes across subagent invocations, preventing unnecessary KV-cache invalidations.
