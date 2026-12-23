[English](README.md) | 简体中文

# 原语 03 — 输出分页与落盘（Output Pagination）

对比**无界原始输出直出**（`naive.py`：`NaiveOutputHandler`）与**首尾预览 + 落盘句柄 + 游标分页**（`hardened.py`：`HardenedOutputHandler`、`OutputPage`）。

## 为什么重要

大型测试日志、编译输出和 MCP 响应可能在单次调用中撑爆上下文。反之，静默字符截断会砍掉末尾失败汇总且不给模型任何提示，诱导模型基于残缺信息给出错误结论。

## `hardened.py` 的核心改进

1. **字节与行数双上限：** 默认 `max_bytes=10_240`（10 KiB）与 `max_lines=256`，对齐 OpenAI Codex CLI 的截断上限（[`openai/codex#6426`](https://github.com/openai/codex/issues/6426)）。
2. **首尾双端预览：** 同时保留开头调用上下文与结尾报错汇总。
3. **落盘句柄：** 将完整原始输出原样写入磁盘并返回稳定句柄（`spill_<hash>`），类似 Cursor 的 MCP 落盘指针机制（[官方论坛](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)）。
4. **游标分页：** 提供 `read_page(handle_id, cursor, limit_lines)` 及显式截断标记与提示，确保中段关键信息可恢复（`make bench` 中恢复率 `2/2`）。

## 何时不应使用

在没有持久化文件系统或无法继续调用 `read_page` 的无状态场景中，不要返回无效的落盘句柄。

## 调用示例

```python
from primitives import load_primitive

hard_mod = load_primitive("03_output_pagination", "hardened")
handler = hard_mod.HardenedOutputHandler(spill_dir="/tmp/spills")
```

---
**相关教程：** [03 — 上下文与记忆工程](../../docs/zh-CN/03-context-and-memory-engineering.md) | **首页：** [README](../../README.zh-CN.md)
