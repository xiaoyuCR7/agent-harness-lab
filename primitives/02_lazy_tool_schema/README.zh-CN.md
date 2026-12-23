[English](README.md) | 简体中文

# 原语 02 — 延迟工具 Schema 加载（Lazy Tool Schema）

对比**全量热加载**（`naive.py`：`NaiveToolRegistry`）与**延迟按需发现 + 追加式缓存稳定加载**（`hardened.py`：`HardenedToolRegistry`）。

## 为什么重要

当 MCP 工具库扩展到几十个工具时，每轮把所有 Schema 序列化进模型上下文会消耗数千 Token。更糟的是，会话中途按注册顺序插入新工具会击穿整个 KV-Cache 前缀缓存。

## `hardened.py` 的核心改进

1. **冻结前缀工具列表：** 仅在前缀最前方序列化 `tool_search` 与少量显式常驻核心工具，并对 JSON 键排序。
2. **BM25 + 正则检索：** 延迟工具建立本地索引，按需发现并限制返回数量 `limit`（理念对齐 [Anthropic Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)）。
3. **追加式加载：** 新发现的工具定义以 `tool_reference` 块追加至动态对话层，即使中途新增工具也不破坏静态前缀。
4. **诚实权衡统计：** 同时报告累计 Schema Token 与缓存前缀复用率。注意：在 Anthropic API 中，`defer_loading: true` 控制的是**模型上下文窗口**，而非 HTTP 请求体本身。

## 如何解读基准数据

累计 Schema Token 从 **61,152 降至 16,832（-72.5%）**，前缀失效从 **1 → 0**。缓存复用*比率*看似下降（**83.1% → 75.2%**），仅因为去掉膨胀的静态全量工具表后分母大幅变小。

## 何时不应使用

如果工具总数少于约 8–10 个且几乎每轮都会用到，直接常驻加载可省去额外的发现调用延迟。

## 调用示例

```python
from primitives import load_primitive

hard_mod = load_primitive("02_lazy_tool_schema", "hardened")
reg = hard_mod.HardenedToolRegistry(tools=catalog, pinned_names={"fs_read_file"}, default_limit=3)
```

---
**相关教程：** [02 — 工具设计与 Schema 加载](../../docs/zh-CN/02-tool-design-and-schema-loading.md) | **首页：** [README](../../README.zh-CN.md)
