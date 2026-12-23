[English](../en/05-control-loops-retries-and-budgets.md) | 简体中文

# 05 — 控制循环、重试与预算

## 核心问题与失效模式

缺少机械停机规则时，编程 Agent 很容易陷入**死循环（doom loop）**——反复调用同一条注定失败的命令（有时仅 JSON 键顺序不同），直到超时或耗尽预算。

## 架构：参数指纹 + 指数退避 + 熔断器

```text
工具调用 (tool, args)
   |
   v
规范化指纹: sha256(tool + sorted_compact_json(args))
   |
   +--> failure_count >= max_identical_failures? ---> 熔断打开（阻断 + 注入换策略提示）
   +--> cumulative_tokens + step > budget?       ---> 硬停机（汇总现状并请求人工介入）
   |
   v
执行 -> 若报错：累加计数、计算指数退避、注入恢复提示
```

在本仓离线基准（`05_loop_breaker`）中，规范化指纹把浪费的重复调用从 `7` 次降到 `1` 次（`-85.7%`），浪费 Token 从 `399` 降到 `57`（`-85.7%`），在第 `3` 次调用时以 `circuit_open:identical_failure_limit:run_pytest` 熔断停机，退避序列为 `[0.5, 1.0]`，并附加 `2` 条恢复提示。

## 四维正交预算控制

不要只限制步数，而应同时跟踪**四个正交维度**：
1. **单调用连续失败上限**（如 `max_identical_failures=2`）
2. **累计 Token 预算**（输入 + 非缓存 + 输出）
3. **挂钟超时上限**（单次工具超时 + 会话总超时）
4. **无动作轮次占比（no-action turn ratio）** — 来自 *The Scaffold Effect in Coding Agents*（[arXiv:2607.22585](https://arxiv.org/abs/2607.22585)），指既未修改文件也未发出新命令的空转轮次

## 确定性回放、恢复与分叉

将每次工具调用封装为 `(turn, fingerprint, canonical_args, status, output_handle, token_cost)` 写入只追加日志：
- **回放（Replay）：** 零 API 成本地用新 Harness 逻辑重放历史输出。
- **恢复（Resume）：** 崩溃或限流后从最近检查点续跑。
- **分叉（Fork）：** 从任意历史检查点分叉，对比不同策略表现。

## 何时不应过激触发熔断

- **合法轮询或偶发外部检查**（如等待 CI 状态或容器就绪探针）本就需要用相同只读参数重试，应豁免或改用超时策略。
- **状态已发生变化后的重跑：** 如果两次相同 `pytest` 调用之间用户/模型修改了文件，应当重置失败计数，否则熔断器会误拦一次有效验证。

## 参考原语

- 可运行对比：[`primitives/05_loop_breaker/`](../../primitives/05_loop_breaker/README.zh-CN.md)（`NaiveRetryLoop` vs. `LoopBreaker`、`canonical_call_fingerprint`）。

## 工程检查清单

- [ ] 哈希去重前先规范化 JSON 参数（`sort_keys=True`）。
- [ ] 对瞬时故障使用有界指数退避，严禁无限等待。
- [ ] 阻断时注入明确的恢复提示，告诉模型*为什么*被拦截以及该如何换思路。
- [ ] 每次熔断或超预算停机都输出结构化 `stop_reason`。

---
**上一章：** [← 04 — 子 Agent、异步与隔离](04-subagents-async-and-isolation.md) | **下一章：** [06 — 安全、权限与沙箱 →](06-security-permissions-and-sandboxing.md)
