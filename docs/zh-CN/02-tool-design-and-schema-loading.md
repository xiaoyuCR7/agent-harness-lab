[English](../en/02-tool-design-and-schema-loading.md) | 简体中文

# 02 — 工具设计与 Schema 加载

> **核心信条：** *前缀保持小而冻结；低频工具按需再加载。*

> **本章你将学到：** 延迟 `tool_search` 如何在零前缀失效的前提下把 Schema Token 削减 72.5%，以及 Anthropic API 中 `defer_loading: true` 的真实边界。  
> **跳过本章的典型症状：** 每轮对话都为几十个根本用不到的 MCP 工具 Schema 付费，中途加一个工具就击穿整段提示词缓存。

## 核心问题与失效模式

一次性全量注入 30–60 个 MCP 工具 Schema，会在每一轮对话前白白占用数千 Token——哪怕用户这次只用到两个工具。如果会话中途按注册顺序插入新工具，还会直接击穿 KV-Cache 前缀缓存。

## 架构：冻结前缀 + 延迟按需发现

```text
Naive（全量热加载）：
  [System Prompt] [Tool 1 .. Tool 40 .. Tool 41*] [User Query]
                                   ^ 中途加工具直接破坏前缀！

Hardened（延迟发现 + 追加式加载）：
  [System Prompt] [tool_search + pinned core] | [tool_ref: git_diff] [User Query]
  <---------- 冻结的静态前缀 ----------------> | <-------- 动态后缀 ----------->
```

> **重要 API 细节（`defer_loading: true`）：** 在 [Anthropic Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)（`tool_search_tool_regex_20251119` 与 `tool_search_tool_bm25_20251119`）中，`defer_loading: true` 控制的是**是否进入模型上下文窗口**，而*不是*从 HTTP 请求体里删除。调用方仍需在 `tools` 数组中传入定义（上限 10,000 个延迟工具；默认 `limit` 为 `5`；建议保留 3–5 个高频工具不延迟；至少保留 1 个非延迟工具；标记 `defer_loading: true` 的工具不能附加 `cache_control`）。OpenAI Responses API 在 GPT-5.4+ 上同样支持带 `defer_loading: true` 的 `tool_search`（[Scalekit, 2026-10-29](https://www.scalekit.com/blog/tool-search-ai-agents)）。

在 Claude Code 中，延迟模式下保持首轮工具列表不变，还能确保会话中途 MCP Server 断连或新增工具不会让前缀缓存失效（[提示词缓存文档](https://code.claude.com/docs/en/prompt-caching)）。

## 原子化与幂等工具设计原则

1. **职责单一、边界清晰：** 优先提供 `git_diff(target)`、`db_inspect_schema(table)`，而非大而全的 `run_everything(mode, blob)`。
2. **结构化可执行报错：** 不要只返回 `"413 Payload Too Large"`，而是返回 `"已省略 600 行；请调用 read_page(handle_id, cursor) 或缩小查询范围"`。
3. **显式幂等键：** 对写入型工具支持幂等键，确保网络超时重试不会造成重复副作用。

## 权衡对比：全量热加载 vs. 延迟发现

| 维度 | 全量热加载 | 延迟发现（`tool_search`） |
| :--- | :--- | :--- |
| 模型上下文 Token 占用 | 高（6 轮累计 `61,152`） | 极低（`16,832`，**-72.5%**） |
| 额外检索轮次 | 无 | 首次进入新领域时需多 1 次发现调用 |
| 会话中途新增工具 | 击穿静态前缀（`1` 次） | 零失效（`0` 次） |
| 前缀缓存复用率 | 看似更高（`83.1%`） | 略低（`75.2%`），但分母小得多 |

## 亲手运行

```bash
python3 -c "from eval.runner import run_lazy_tool_schema_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**预期输出（节选）：**

```json
{
  "naive": {
    "cumulative_schema_tokens": 61152,
    "avg_loaded_tools": 40.5,
    "max_loaded_tools": 41,
    "cache_prefix_reuse_ratio": 0.8313,
    "prefix_invalidations": 1
  },
  "hardened": {
    "cumulative_schema_tokens": 16832,
    "avg_loaded_tools": 11.0,
    "max_loaded_tools": 16,
    "dynamic_tool_discovered": true,
    "cache_prefix_reuse_ratio": 0.7523,
    "prefix_invalidations": 0
  }
}
```

## 2 分钟小实验

打开 [`primitives/02_lazy_tool_schema/hardened.py`](../../primitives/02_lazy_tool_schema/hardened.py)，查看 `HardenedToolRegistry.build_turn_payload(user_query, search_query, mode, limit)`。尝试从默认的 `mode="bm25"` 切换到 `mode="regex"`（例如 `search_query=r"^db_"`），或把 `limit`（类默认 `4`，`eval/runner.py` 使用 `3`）调小到 `2`，观察单轮 `schema_tokens`（以及累计 `cumulative_schema_tokens`）的变化。

## 何时不应使用延迟发现

如果 Agent 只有 **8–10 个以内的小型工具**且几乎每轮都会用到，直接常驻加载反而更省延迟。

## 参考原语

- 可运行对比：[`primitives/02_lazy_tool_schema/`](../../primitives/02_lazy_tool_schema/README.zh-CN.md)（`NaiveToolRegistry` vs. `HardenedToolRegistry`）。

## 本章自检清单

- [ ] 序列化前确定性排序工具 JSON 键（`sort_keys=True`）。
- [ ] 只在冻结前缀中常驻 3–5 个最高频工具与 `tool_search`。
- [ ] 同时支持自然语言（`bm25`）与正则（`regex`）检索，并限制返回数量 `limit`。
- [ ] 评估时始终把**累计 Schema Token 总量**和**前缀复用率**并排看。

---
**上一章：** [← 01 — 架构与心智模型](01-architecture-and-mental-model.md) | **下一章：** [03 — 上下文与记忆工程 →](03-context-and-memory-engineering.md)
