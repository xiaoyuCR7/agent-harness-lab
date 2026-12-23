English | [简体中文](README.zh-CN.md)

# Primitive 01 — Context Compaction

Compares **naive sliding-window truncation** (`naive.py`) against **structured, anchor-preserving, cache-friendly compaction** (`hardened.py`).

## Why It Matters

In long multi-turn coding sessions, raw tail truncation silently drops early constraints, modified file paths, and unresolved errors. Worse, injecting volatile metadata (timestamps, git branch lines, request IDs) ahead of the system prompt breaks KV-cache prefix matching on every turn.

## What `hardened.py` Changes

1. **Frozen static prefix:** Volatile turn metadata is appended in the dynamic suffix rather than prepended inside the system prompt.
2. **`PreCompact` hook:** Fires a callback before evicting turns (modeled on late-2026 CLI hook lifecycles such as Gemini CLI's `PreCompress`).
3. **Structured anchor extraction:** Extracts and deduplicates constraints, modified files, open unresolved errors, and active skill IDs into a compact `<compaction_checkpoint>` preamble.
4. **Multi-round persistence:** Merges newly extracted anchors with prior checkpoints so repeated compactions do not gradually erode invariants.

## Usage

```python
from primitives import load_primitive

hard_mod = load_primitive("01_context_compaction", "hardened")
compactor = hard_mod.HardenedCompactor(system_prompt="...", token_budget=950, keep_last_n=6)
```
