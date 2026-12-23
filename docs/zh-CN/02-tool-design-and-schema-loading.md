[English](../en/02-tool-design-and-schema-loading.md) | 简体中文

# 02 — 工具设计与 Schema 加载

## 核心问题与失效模式

一次性向提示词注入 30–60 个 MCP 工具的完整 Schema，会让每一轮在用户提问前就浪费数千 Token；更糟的是，会话中途按插入顺序注册新工具会直接破坏 KV-Cache 前缀匹配。

## 架构：冻结前缀 + 延迟按需发现

```text
Naive（全量热加载）:
  [系统提示词] [工具 1 .. 工具 40 .. 新增工具 41*] [用户提问]
                                      ^ 中途新增直接击穿前缀!

Hardened（延迟发现 + 追加式加载）:
  [系统提示词] [tool_search + 置顶核心] | [tool_ref: git_diff] [用户提问]
  <----------- 冻结静态前缀 -----------> | <--------- 动态后缀 --------->
```

## 原子化与幂等工具设计原则

1. **单一职责契约：** 优先使用 `git_diff(target)`、`db_inspect_schema(table)`，避免大而全的万能工具。
2. **可执行的结构化报错：** 不要只返回 `"413 Payload Too Large"`，而是提示 `"已省略 600 行，请调用 read_page(handle_id, cursor) 或缩小过滤范围"`。
3. **显式幂等性：** 写操作工具支持幂等键，确保超时重试安全可靠。

## 权衡对比：全量热加载 vs. 延迟发现

| 维度 | 全量热加载 | 延迟发现（`tool_search`） |
| :--- | :--- | :--- |
| 初始 Token 开销 | 高（随目录规模线性增长） | 极低（仅 `tool_search` + 少量核心工具） |
| 额外检索开销 | 无 | 首次进入新领域需一次检索 |
| 中途新增工具 | 击穿静态前缀 | 零前缀失效（仅追加动态后缀） |
| 前缀复用率指标 | 可能看起来*更高*（重复发送大块） | 小轮次比率略低，但总 Token 显著减少 |

## 参考原语

- 可运行对照实现：[`primitives/02_lazy_tool_schema/`](../../primitives/02_lazy_tool_schema/)（`naive.py` vs. `hardened.py`）。

## 工程检查清单

- [ ] 序列化工具 JSON 时强制使用 `sort_keys=True` 保证字节级稳定。
- [ ] 前缀头部仅固定 `tool_search` 与 1–3 个最高频核心工具。
- [ ] 同时支持自然语言（`bm25`）与精确匹配（`regex`）并限制返回上限。
- [ ] 基准报告中同时呈现**累计 Schema Token** 与**前缀失效次数**。

---
**上一章：** [← 01 — 架构与心智模型](01-architecture-and-mental-model.md) | **下一章：** [03 — 上下文与记忆工程 →](03-context-and-memory-engineering.md)
