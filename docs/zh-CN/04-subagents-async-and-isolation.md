[English](../en/04-subagents-async-and-isolation.md) | 简体中文

# 04 — 子 Agent、异步与隔离

> **核心信条：** *让子任务在隔离栈里放开探索，只把有界事实交回父线程。*

> **本章你将学到：** 隔离子栈如何把父上下文压缩 87.8% 同时 100% 保留目标与约束，以及并发写入时为何必须用 `git worktree` 隔离。  
> **跳过本章的典型症状：** 探索日志和排错分支全堆在主线程里，后续每轮都在重复为噪声付费并频繁击穿父前缀缓存。

## 核心问题与失效模式

在单一主对话线程里执行大量探索性搜索、测试排错与多文件审计，会导致**上下文污染**：走入死胡同的噪声工具输出会永久留在父上下文里，让后续每一轮都为无效信息买单。

## 架构：隔离子栈 + Git Worktree 隔离

```text
父线程（冻结系统前缀 + 目标 + 硬约束）
   |
   +--> 子 Agent A（临时栈，worktree: wt-auth-01） ---> 有界交接 JSON
   +--> 子 Agent B（临时栈，worktree: wt-db-02）   ---> 有界交接 JSON
   +--> 子 Agent C（临时栈，worktree: wt-http-03） ---> 有界交接 JSON
   |
   v
父线程仅汇总 3 份紧凑交接包（4,128 个原始子任务噪声 Token 被丢弃）
```

## 结构化交接契约

每个子 Agent 都应返回固定、有界的契约对象（见 [`primitives/04_subagent_isolation/hardened.py`](../../primitives/04_subagent_isolation/hardened.py) 的 `SubagentHandoff`），而不是自由长段落：

- `task`：简明子任务标识
- `status`：`"ok" | "partial" | "blocked"`
- `summary`：硬上限摘要（如 `<= 240` 字符）
- `files_touched`：去重后的工作区路径列表
- `open_errors`：仅未解决报错
- `verification`：精确测试/检查命令结果
- `worktree_id`（可选）：并行写入时的 Git Worktree 标识

## 并行扇出与异步任务

- **只读扇出：** 可安全地并行启动多个子 Agent 栈扫描独立模块。
- **写入隔离：** 为每个并发写代码的子 Agent 分配独立 `git worktree`，避免工作树文件冲突与 index 锁竞争。
- **注意缓存 TTL：** 在 Claude Code 中，子 Agent 默认使用 **5m** 提示词缓存 TTL（而订阅额度内主对话为 **1h**；见[提示词缓存文档](https://code.claude.com/docs/en/prompt-caching)）。

## 亲手运行

```bash
python3 -c "from eval.runner import run_subagent_isolation_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**预期输出（节选）：**

```json
{
  "naive": {
    "parent_tokens": 5232,
    "parent_message_count": 40,
    "cache_prefix_reuse_ratio": 0.0078,
    "prefix_invalidations": 2,
    "goal_retention": 1.0
  },
  "hardened": {
    "parent_tokens": 638,
    "parent_message_count": 4,
    "handoff_count": 3,
    "cache_prefix_reuse_ratio": 0.54,
    "prefix_invalidations": 0,
    "goal_retention": 1.0
  }
}
```

## 2 分钟小实验

打开 [`primitives/04_subagent_isolation/hardened.py`](../../primitives/04_subagent_isolation/hardened.py)，用 `IsolatedSubagentRunner(parent_system_prompt, goal, constraints)` 多跑一个输出长达 500 行的子任务，验证 `len(runner.snapshot().parent_messages)`（即 `parent_message_count` 指标）只增加 **1** 条交接消息。

## 何时不应使用子 Agent

- **高度耦合的顺序修改：** 如果第 2 步需要第 1 步的逐行推理细节，摘要会损失关键语境。
- **极小的单文件查询：** 启动子栈会多一次系统提示词开销。像 [Pi](https://github.com/earendil-works/pi) 这样的极简框架就默认不内置子 Agent。

## 参考原语

- 可运行对比：[`primitives/04_subagent_isolation/`](../../primitives/04_subagent_isolation/README.zh-CN.md)（`NaiveSingleThreadRunner` vs. `IsolatedSubagentRunner`）。

## 本章自检清单

- [ ] 显式将父任务目标与硬约束传入每个子栈。
- [ ] 在交接包注入父线程前强制执行字符与条目上限。
- [ ] 绝不让两个并发写子 Agent 共享同一可变工作目录。
- [ ] 在多次子 Agent 调用间保持父系统前缀字节级一致。

---
**上一章：** [← 03 — 上下文与记忆工程](03-context-and-memory-engineering.md) | **下一章：** [05 — 控制循环、重试与预算 →](05-control-loops-retries-and-budgets.md)
