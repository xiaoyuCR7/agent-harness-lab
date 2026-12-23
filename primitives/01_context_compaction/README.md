English | [简体中文](README.zh-CN.md)

# Primitive 01 — Context Compaction

Compares **naive sliding-window truncation** (`naive.py`: `NaiveCompactor`) against **structured, anchor-preserving, cache-friendly compaction** (`hardened.py`: `HardenedCompactor`, `extract_anchors`, `CompactionAnchors`).

## Why It Matters

In long multi-turn coding sessions, raw tail truncation silently drops early constraints, modified file paths, unresolved errors, and active skills. Worse, injecting volatile metadata (timestamps, git branch lines, request IDs) ahead of the system prompt breaks KV-cache prefix matching on every turn.

## What `hardened.py` Changes

1. **Frozen static prefix:** Volatile turn metadata is appended in the dynamic suffix rather than prepended inside the system prompt.
2. **`PreCompact` hook:** Fires a callback before evicting turns (modeled on late-2026 CLI hook lifecycles; note that Gemini CLI's `PreCompress` is advisory-only and cannot block compression, per [Gemini CLI Hooks](https://geminicli.com/docs/hooks/reference/)).
3. **Structured anchor extraction:** Extracts and deduplicates constraints, modified files, open unresolved errors, and active skill IDs (inspired by the [Active Skill Ledger](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)) into a compact `<compaction_checkpoint>` preamble.
4. **Multi-round persistence:** Merges newly extracted anchors with prior checkpoints so repeated compactions do not gradually erode invariants.

## Reading the Benchmark Result

In `make bench`, anchor recall jumps from **10.0% → 100.0% (+90.0 pp)** and prefix invalidations drop from **19 → 0** (`0.9% → 25.6%` reuse). Final token count rises slightly (**968 → 1,149, `+181`**) because preserving structured anchors costs a small, predictable budget instead of silently forgetting rules.

## When NOT to Use

Skip compaction altogether on short sessions below ~50% of your context budget, since any summarization or eviction trades raw detail for space.

## Usage

```python
from primitives import load_primitive

hard_mod = load_primitive("01_context_compaction", "hardened")
compactor = hard_mod.HardenedCompactor(system_prompt="...", token_budget=950, keep_last_n=6)
```

---
**Related tutorial:** [03 — Context & Memory Engineering](../../docs/en/03-context-and-memory-engineering.md) | **Home:** [README](../../README.md)
