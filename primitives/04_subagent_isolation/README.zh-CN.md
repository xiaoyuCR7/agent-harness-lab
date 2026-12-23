[English](README.md) | 简体中文

# 原语 04 — 子 Agent 上下文隔离（Subagent Isolation）

对比**单线程上下文全量堆积**（`naive.py`）与**隔离子栈执行 + 有界结构化交接包**（`hardened.py`）。

## 为什么重要

如果把所有探索性搜索日志、失败调试分支与子任务输出都塞进主对话线程，主上下文会迅速膨胀，后续每一轮都要反复支付噪声 Token 成本并破坏前缀稳定性。

## `hardened.py` 的核心改进

1. **隔离子栈：** 每个子任务在独立临时消息栈中运行，结束后丢弃中间噪声。
2. **有界交接契约：** 仅将校验后的 `SubagentHandoff`（`task`、`status`、`summary`、`files_touched`、`open_errors`、`verification` 及可选 `worktree_id`）回传主上下文。
3. **冻结父前缀：** 子 Agent 调用过程中主系统前缀保持不变，避免 KV-Cache 频繁重建。
