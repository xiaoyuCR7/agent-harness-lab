[English](README.md) | 简体中文

# 原语 04 — 子 Agent 上下文隔离（Subagent Isolation）

对比**诚实的单线程全量堆积**（`naive.py`：`NaiveSingleThreadRunner`）与**并行隔离子消息栈 + 有界结构化交接包**（`hardened.py`：`IsolatedSubagentRunner`、`SubagentHandoff`）。

## 为什么重要

当探索性 grep 日志、试错分支与并行子任务输出全部堆进父线程时，父上下文迅速膨胀、冲破工作预算，并彻底稀释关键决策信号的信噪比。

## `hardened.py` 的核心改进

1. **去掉稻草人基线：** `v0.3.0` 中 `naive.py` 与 `hardened.py` 均冻结 `parent_system_prompt`（前缀失效诚实报告为 `0 → 0`）。
2. **隔离子栈与并行扇出：** `run_subtasks_parallel(...)` 通过 `ThreadPoolExecutor` 并发执行子任务，并按输入顺序确定性合并（`make bench` 隔离 `4,128` 原始子任务 Token）。
3. **有界交接契约：** 仅将截断后的 `SubagentHandoff`（`task`、`status`、`summary`、`files_touched`、`open_errors`、`verification`、可选 `worktree_id`）写入父上下文。
4. **真实预算与信噪比收益：** 父 Token `5,232 → 638（-87.8%）`，消息数 `40 → 4`，`@2,500` 预算溢出 `2 → 0`，信噪比 `1.1% → 64.6%`。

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
