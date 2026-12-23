[English](../en/04-subagents-async-and-isolation.md) | 简体中文

# 04 — 子 Agent、异步与隔离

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

在本仓离线基准（`04_subagent_isolation`）中，父上下文 Token 从 `5,232` 降至 `638`（`-87.8%`），消息数从 `40` 降至 `4`，前缀失效从 `2` 次降至 `0` 次，父前缀复用率从 `0.8%` 升至 `54.0%`，目标与约束保留率保持 `100%`。

## 结构化交接契约

每个子 Agent 都应返回固定、有界的契约对象（见 `primitives/04_subagent_isolation/hardened.py` 的 `SubagentHandoff`），而不是自由长段落：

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
- **异步完成通知：** 后台任务结束时只向父线程发送一份紧凑状态包，而非在父循环中轮询原始日志。
- **注意缓存 TTL：** 在 Claude Code 中，子 Agent 默认使用 **5m** 提示词缓存 TTL（而订阅额度内主对话为 **1h**；见[提示词缓存文档](https://code.claude.com/docs/en/prompt-caching)）。

## 何时不应使用子 Agent

- **高度耦合的顺序修改：** 如果第 2 步需要第 1 步的逐行推理细节，压缩后的交接包会损失关键语境。
- **极小的单文件查询：** 启动子栈会多一次系统提示词开销。像 [Pi](https://github.com/earendil-works/pi) 这样的极简框架就刻意默认不内置子 Agent。

## 参考原语

- 可运行对比：[`primitives/04_subagent_isolation/`](../../primitives/04_subagent_isolation/README.zh-CN.md)（`NaiveSingleThreadRunner` vs. `IsolatedSubagentRunner`）。

## 工程检查清单

- [ ] 显式将父任务目标与硬约束传入每个子栈。
- [ ] 在交接包注入父线程前强制执行字符与条目上限。
- [ ] 绝不让两个并发写子 Agent 共享同一可变工作目录。
- [ ] 在多次子 Agent 调用间保持父系统前缀字节级一致。

---
**上一章：** [← 03 — 上下文与记忆工程](03-context-and-memory-engineering.md) | **下一章：** [05 — 控制循环、重试与预算 →](05-control-loops-retries-and-budgets.md)
