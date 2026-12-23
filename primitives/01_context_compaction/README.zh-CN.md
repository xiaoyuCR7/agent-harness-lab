[English](README.md) | 简体中文

# 原语 01 — 上下文压缩（Context Compaction）

对比**朴素滑动窗口截尾**（`naive.py`：`NaiveCompactor`）与**结构化、保留锚点且缓存友好的压缩**（`hardened.py`：`HardenedCompactor`、`extract_anchors`、`CompactionAnchors`）。

## 为什么重要

在多轮长编程会话中，直接截尾会静默丢弃早期约束、已修改文件路径、未解决报错和活跃技能。更糟的是，把易变元数据（时间戳、Git 分支名、请求 ID）放在系统提示词之前，会导致每一轮都击穿 KV-Cache 前缀缓存。

## `hardened.py` 的核心改进

1. **冻结静态前缀：** 将易变轮次元数据追加到动态后缀，而不是插入系统提示词前。
2. **`PreCompact` 钩子：** 在驱逐历史轮次前触发回调（借鉴 2026 年末 CLI Hook 生命周期；注意 Gemini CLI 的 `PreCompress` 仅作只读通知、无法阻断压缩，见 [Gemini CLI Hooks](https://geminicli.com/docs/hooks/reference/)）。
3. **结构化锚点提取：** 提取并去重硬约束、已修改文件、未解决报错与活跃技能 ID（参考 [Active Skill Ledger](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)），写入紧凑的 `<compaction_checkpoint>` 摘要头。
4. **多轮持久化：** 将新提取的锚点与上一轮检查点合并，避免连续压缩导致规则被逐渐磨平。

## 如何解读基准数据

在 `make bench` 中，锚点召回率从 **10.0% → 100.0%（+90.0 pp）**，前缀失效从 **19 → 0**（复用率 `0.9% → 25.6%`）。最终 Token 略增（**968 → 1,149，`+181`**），这是保留结构化锚点所付出的可控开销，远好于静默遗忘早期约束。

## 何时不应使用

如果会话长度仍低于上下文预算约 50%，不要提前触发压缩，因为任何压缩都会损失部分原始细节。

## 调用示例

```python
from primitives import load_primitive

hard_mod = load_primitive("01_context_compaction", "hardened")
compactor = hard_mod.HardenedCompactor(system_prompt="...", token_budget=950, keep_last_n=6)
```

---
**相关教程：** [03 — 上下文与记忆工程](../../docs/zh-CN/03-context-and-memory-engineering.md) | **首页：** [README](../../README.zh-CN.md)
