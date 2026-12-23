[English](../en/04-subagents-async-and-isolation.md) | 简体中文

# 04 — 子 Agent、异步与隔离

## 核心问题与失效模式

把大量探索性检索、失败调试分支与多模块审查全塞进同一主线程，会造成**上下文污染**：中间噪声永久滞留父上下文，后续每一轮都得重复支付 Token 成本。

## 架构：隔离子栈 + Git Worktree 隔离

```text
主线程（冻结系统前缀 + 目标 + 硬约束）
   |
   +--> 子 Agent A（临时子栈，worktree: wt-auth-01）---> 有界交接 JSON
   +--> 子 Agent B（临时子栈，worktree: wt-db-02）  ---> 有界交接 JSON
   +--> 子 Agent C（临时子栈，worktree: wt-http-03）---> 有界交接 JSON
   |
   v
主线程仅汇总 3 份紧凑交接包（探索噪声就地丢弃）
```

## 结构化交接契约

子 Agent 返回给父线程的结果应遵循固定、有界的 JSON Schema：

- `task`：子任务标识
- `status`：`"ok" | "partial" | "blocked"`
- `summary`：有长度上限的摘要（如 `<= 240` 字符）
- `files_touched`：去重后的修改文件路径
- `open_errors`：仅未解决报错
- `verification`：实际执行的验证命令与结果
- `worktree_id`（可选）：并行写任务使用的 Git Worktree 标识

## 并行扇出与异步任务

- **只读扇出：** 独立的仓库扫描任务可安全并发运行在各自隔离栈中。
- **写操作隔离：** 并行修改代码的子 Agent 应各自绑定独立的 `git worktree`，避免工作区与索引锁冲突。
- **异步通知：** 后台长任务完成后只向主循环推送一条紧凑状态包，避免在主线程轮询大段日志。

## 参考原语

- 可运行对照实现：[`primitives/04_subagent_isolation/`](../../primitives/04_subagent_isolation/)（`naive.py` vs. `hardened.py`）。

## 工程检查清单

- [ ] 向每个子栈显式传递主目标与硬约束。
- [ ] 在交接包写入父上下文前执行字段与长度上限校验。
- [ ] 禁止两个并发写子 Agent 共享同一可变工作目录。
- [ ] 跨子 Agent 调用保持父线程系统前缀字节级一致。

---
**上一章：** [← 03 — 上下文与记忆工程](03-context-and-memory-engineering.md) | **下一章：** [05 — 控制循环、重试与预算 →](05-control-loops-retries-and-budgets.md)
