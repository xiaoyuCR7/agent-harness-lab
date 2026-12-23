[English](../en/05-control-loops-retries-and-budgets.md) | 简体中文

# 05 — 控制循环、重试与预算

## 核心问题与失效模式

缺乏机械化终止规则时，编程 Agent 极易陷入 **doom loop（死循环）**：反复调用同一个失败的工具（有时仅仅是 JSON 键顺序微调），直到耗尽超时或账单预算。

## 架构：参数指纹 + 指数退避 + 熔断器

```text
工具调用 (tool, args)
   |
   v
规范化指纹: sha256(tool + sorted_compact_json(args))
   |
   +--> failure_count >= max_identical_failures? ---> 熔断阻断（注入恢复提示）
   +--> cumulative_tokens + step > budget?       ---> 硬停止（总结进度并请求缩窄范围）
   |
   v
执行 -> 若报错：累加计数、计算指数退避、注入策略切换提示
```

## 四维预算控制

不要只限制步数，应同时监控四个正交维度：
1. **同指纹连续失败上限**（如 `max_identical_failures=2`）
2. **累计 Token 预算**（输入 + 未命中缓存 + 输出）
3. **墙钟超时**（单次工具调用与整体会话）
4. **无动作轮次占比**（既无文件修改也无新命令的空转轮次）

## 确定性回放、恢复与分叉

将每次工具调用信封 `(turn, fingerprint, canonical_args, status, output_handle, token_cost)` 追加写入日志：
- **回放（Replay）：** 零 API 调用离线验证 Harness 策略变更。
- **恢复（Resume）：** 崩溃或限流后从最近已验证检查点继续执行。
- **分叉（Fork）：** 从历史检查点切出新分支对比不同策略。

## 参考原语

- 可运行对照实现：[`primitives/05_loop_breaker/`](../../primitives/05_loop_breaker/)（`naive.py` vs. `hardened.py`）。

## 工程检查清单

- [ ] 指纹哈希前必须使用 `sort_keys=True` 规范化 JSON 参数。
- [ ] 对瞬时故障使用有界指数退避，绝不无限休眠。
- [ ] 阻断重复调用时返回清晰的恢复提示，说明为何被拦截。
- [ ] 触发熔断或预算停止时记录结构化 `stop_reason`。

---
**上一章：** [← 04 — 子 Agent、异步与隔离](04-subagents-async-and-isolation.md) | **下一章：** [06 — 安全、权限与沙箱 →](06-security-permissions-and-sandboxing.md)
