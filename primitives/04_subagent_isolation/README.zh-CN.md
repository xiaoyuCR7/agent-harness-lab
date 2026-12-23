[English](README.md) | 简体中文

# 原语 04 — 子 Agent 上下文隔离（Subagent Isolation）

对比**单线程历史全量堆积**（`naive.py`：`NaiveSingleThreadRunner`）与**隔离子消息栈 + 有界结构化交接包**（`hardened.py`：`IsolatedSubagentRunner`、`SubagentHandoff`）。

## 为什么重要

当探索性 grep 日志、试错分支与并行子任务输出全部堆进父线程时，父上下文迅速膨胀，后续每轮都要为噪声重复付费。

## `hardened.py` 的核心改进

1. **隔离子栈：** 每个子任务在独立临时消息列表中执行，完成后丢弃原始探索日志（`make bench` 中隔离了 `4,128` 个原始子任务 Token）。
2. **有界交接契约：** 仅将校验后的 `SubagentHandoff`（`task`、`status`、`summary`、`files_touched`、`open_errors`、`verification`、可选 `worktree_id`）写入父上下文。
3. **冻结父前缀：** 子任务调用期间父系统前缀保持字节不变（前缀失效 `2 → 0`，复用率 `0.8% → 54.0%`）。

## 何时不应使用

极小的单文件查询，或高度耦合、需要逐行推理衔接的连续修改，不适合拆分为子 Agent。

## 调用示例

```python
from primitives import load_primitive

hard_mod = load_primitive("04_subagent_isolation", "hardened")
runner = hard_mod.IsolatedSubagentRunner(
    parent_system_prompt="...",
    goal="Audit auth and DB layers",
    constraints=["No breaking API changes"],
)
```

---
**相关教程：** [04 — 子 Agent、异步与隔离](../../docs/zh-CN/04-subagents-async-and-isolation.md) | **首页：** [README](../../README.zh-CN.md)
