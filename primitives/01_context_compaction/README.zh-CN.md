[English](README.md) | 简体中文

# 原语 01 — 上下文压缩（Context Compaction）

对比**朴素滑动窗口截断**（`naive.py`）与**结构化锚点保留 + 缓存友好压缩**（`hardened.py`）。

## 为什么重要

在长轮次编程会话中，直接丢弃最早的对话会静默丢失初始约束、已修改文件路径与未解决的报错。更糟的是，把易变元数据（时间戳、分支状态、请求 ID）放在系统提示词之前会导致每轮 KV-Cache 前缀全部失效。

## `hardened.py` 的核心改进

1. **冻结静态前缀：** 易变元数据追加到动态尾部，绝不插入系统提示词之前。
2. **`PreCompact` 钩子：** 在驱逐历史轮次前触发回调（借鉴 Gemini CLI `PreCompress` 等 2026 年末 Hook 机制）。
3. **结构化锚点提取：** 自动提取并去重硬约束、已修改文件、未解决报错与活跃技能 ID，生成紧凑的 `<compaction_checkpoint>`。
4. **多轮持久化：** 合并历次压缩提取的锚点，避免连续压缩导致不变量逐步退化。

## 调用示例

```python
from primitives import load_primitive

hard_mod = load_primitive("01_context_compaction", "hardened")
compactor = hard_mod.HardenedCompactor(system_prompt="...", token_budget=950, keep_last_n=6)
```
