English | [简体中文](README.zh-CN.md)

# Primitive 03 — Output Pagination & Spill-to-Disk

Compares **unbounded raw tool output dumps** (`naive.py`: `NaiveOutputHandler`) against **head/tail previews + spill-to-disk handles + cursor-based pagination** (`hardened.py`: `HardenedOutputHandler`, `OutputPage`).

## Why It Matters

Large test suites, compiler logs, and MCP responses can blow through context budgets in a single tool call. Conversely, silent character truncation hides tail failure summaries without warning the model—causing confident answers built on incomplete evidence.

## What `hardened.py` Changes

1. **Byte and line ceilings:** Default `max_bytes=10_240` (10 KiB) and `max_lines=256`, matching OpenAI Codex CLI's truncation ceiling ([`openai/codex#6426`](https://github.com/openai/codex/issues/6426)).
2. **Head + tail preview:** Retains both the opening invocation context and the closing error summary.
3. **Spill-to-disk artifact handle:** Persists the full output unmodified to disk and returns a stable handle ID (`spill_<hash>`), similar to Cursor's MCP spill-to-file pattern ([forum post](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)).
4. **Opaque cursor pagination:** Exposes `read_page(handle_id, cursor, limit_lines)` with explicit truncation markers and next-step hints so buried middle lines stay recoverable (`2/2` recovered in `make bench`).

## When NOT to Use

Do not emit disk handles in stateless environments where the model has no follow-up tool access to call `read_page`.

## Usage

```python
from primitives import load_primitive

hard_mod = load_primitive("03_output_pagination", "hardened")
handler = hard_mod.HardenedOutputHandler(spill_dir="/tmp/spills")
```

---
**Related tutorial:** [03 — Context & Memory Engineering](../../docs/en/03-context-and-memory-engineering.md) | **Home:** [README](../../README.md)
