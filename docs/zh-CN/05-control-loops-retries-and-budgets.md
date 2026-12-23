[English](../en/05-control-loops-retries-and-budgets.md) | 简体中文

# 05 — 控制循环、重试与预算

> **核心信条：** *同一调用连错两次就退避，第三次直接熔断并强制换策略。*

> **本章你将学到：** 规范化参数指纹如何把浪费的重复调用从 `7` 次降到 `1` 次、四维预算该怎么设，以及何时需要重置失败计数。  
> **跳过本章的典型症状：** Agent 只改动 JSON 键顺序就无限重跑同一条失败命令，直到超时或烧干账单。

## 核心问题与失效模式

缺少机械停机规则时，编程 Agent 很容易陷入**死循环（doom loop）**——反复调用同一条注定失败的命令（有时仅 JSON 键顺序不同），直到预算耗尽。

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

## 亲手运行

```bash
python3 -c "from eval.runner import run_loop_breaker_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**预期输出（节选）：**

```json
{
  "naive": {
    "total_calls": 11,
    "failed_calls": 9,
    "wasted_calls": 7,
    "wasted_tokens": 399,
    "stopped_by_breaker": false,
    "recovered": true
  },
  "hardened": {
    "total_calls": 3,
    "failed_calls": 2,
    "wasted_calls": 1,
    "wasted_tokens": 57,
    "stopped_by_breaker": true,
    "stop_reason": "circuit_open:identical_failure_limit:run_pytest",
    "backoff_schedule_sec": [
      0.5,
      1.0
    ],
    "recovery_hints": [
      "Repeated error detected for 'run_pytest' (2x). Next identical attempt will be blocked.",
      "Blocked repeated failing call to 'run_pytest' (fp=3d94966e). Inspect previous error output, change arguments, or pivot to another tool."
    ]
  }
}
```

## 2 分钟小实验

从 [`primitives/05_loop_breaker/hardened.py`](../../primitives/05_loop_breaker/hardened.py) 构造 `LoopBreaker(max_identical_failures=3, token_budget=2000, base_backoff_sec=0.25, max_backoff_sec=4.0)`，并对 `fixtures/loop_trace.json`（由 `make fixtures` 或 `ensure_fixtures()` 生成）中的 `events` 调用 `.run_trace(events)`。观察把 `max_identical_failures` 从 `2` 改成 `3` 后，`backoff_schedule_sec` 与 `wasted_calls` 如何变化。

## 何时不应过激触发熔断

- **合法轮询或偶发外部检查**（等待 CI 或容器就绪）本就需要用相同只读参数重试，应豁免或改用超时策略。
- **文件已修改后的重跑：** 工作区文件变化后应当重置对应 `pytest` 失败计数，否则熔断器会误拦有效验证。

## 参考原语

- 可运行对比：[`primitives/05_loop_breaker/`](../../primitives/05_loop_breaker/README.zh-CN.md)（`NaiveRetryLoop` vs. `LoopBreaker`、`canonical_call_fingerprint`）。

## 本章自检清单

- [ ] 哈希去重前先规范化 JSON 参数（`sort_keys=True`）。
- [ ] 对瞬时故障使用有界指数退避，严禁无限等待。
- [ ] 阻断时注入明确的恢复提示，告诉模型*为什么*被拦截以及该如何换思路。
- [ ] 每次熔断或超预算停机都输出结构化 `stop_reason`。

---
**上一章：** [← 04 — 子 Agent、异步与隔离](04-subagents-async-and-isolation.md) | **下一章：** [06 — 安全、权限与沙箱 →](06-security-permissions-and-sandboxing.md)
