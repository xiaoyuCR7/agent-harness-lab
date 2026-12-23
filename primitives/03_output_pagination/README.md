English | [简体中文](README.zh-CN.md)

# Primitive 03 — Output Pagination & Spill-to-Disk

Compares **unbounded raw tool output dumps** (`naive.py`) against **head/tail previews + spill-to-disk handles + cursor-based pagination** (`hardened.py`).

## Why It Matters

Large test suites, compiler logs, and MCP responses can blow through context budgets in a single tool call. Conversely, silent character truncation hides tail failure summaries without warning the model—causing confident answers built on incomplete evidence.

## What `hardened.py` Changes

1. **Byte and line ceilings:** Default `max_bytes=10_240` (10 KiB) and `max_lines=256`, matching real-world CLI truncation cliffs.
2. **Head + tail preview:** Retains both the opening invocation context and the closing error summary.
3. **Spill-to-disk artifact handle:** Persists the full output unmodified to disk and returns a stable handle ID (`spill_<hash>`).
4. **Opaque cursor pagination:** Exposes `read_page(handle_id, cursor, limit_lines)` with base64 cursors and explicit truncation markers + next-step hints so nothing is silently lost.
