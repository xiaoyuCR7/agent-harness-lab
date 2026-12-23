[English](../en/05-control-loops-retries-and-budgets.md) | 简体中文

# 05 — 控制循环、重试与预算

> **核心信条：** *同一调用连错两次就退避，第三次直接熔断并强制换策略。*

> **本章你将学到：** 规范化 JSON 参数指纹如何在键序变动时依然拦截死循环（浪费调用 `7 → 1`）、如何设计四维正交预算、为何修改文件后**必须**重置失败计数，以及如何设计支持回放/恢复/分叉的 JSONL Cassette 日志。  
> **跳过本章的典型症状：** Agent 只改一下 JSON 键顺序就反复重跑同一条失败的 `run_pytest` 9 次，直到超时或账单耗尽。

---

## 1. 编程 Agent 死循环（Doom Loop）的典型解剖

为什么简单的 `seen.add((tool, str(args)))` 在线上经常失效？因为大模型跨轮次吐出的等价调用往往带着无害的 JSON 键顺序抖动：

```text
Turn 2: run_pytest {"timeout": 5, "target": "tests/test_flaky.py"}  -> TimeoutError
Turn 3: run_pytest {"target": "tests/test_flaky.py", "timeout": 5}  -> TimeoutError（str(args) 不同！）
Turn 4: run_pytest {"timeout": 5, "target": "tests/test_flaky.py"}  -> TimeoutError
...
Turn 10: 仍在盲目重试完全相同的失败调用！
```

在 `fixtures/loop_trace.json` 中，`NaiveRetryLoop` 会硬跑完所有 **11** 条事件，白白浪费 **7 次重复调用**（`399` Token）才碰巧撞上最后一条 `timeout: 30` 的恢复事件。

```text
工具调用 (tool, args)
   |
   v
规范化指纹: sha256(tool + ":" + json.dumps(args, sort_keys=True, separators=(",", ":")))[:16]
   |
   +--> failure_counts[fp] >= max_identical_failures? ---> 熔断打开（阻断 + 换策略提示）
   +--> cumulative_tokens + step_tokens > budget?     ---> 硬停机（汇总进度 + 请求人工介入）
   |
   v
执行 -> 若报错：累加计数、计算有界指数退避、发出恢复提示
     -> 若发生工作区文件编辑：重置测试失败计数！
```

---

## 2. 代码逐行剖析：`naive.py` vs. `hardened.py`

对比 [`primitives/05_loop_breaker/naive.py`](../../primitives/05_loop_breaker/naive.py) 与 [`hardened.py`](../../primitives/05_loop_breaker/hardened.py)。

### 2.1 规范化参数指纹

```python
# naive.py：Python dict 的字符串表示会随键序改变！
args_str = str(event.get("args", {}))
key = (tool, args_str)


# hardened.py：对键序与空白不敏感的 SHA-256 指纹
def canonical_call_fingerprint(tool: str, args: dict[str, Any]) -> str:
    """生成不受字典键顺序影响的确定性指纹。"""
    payload = f"{tool}:{json_dumps_canonical(args)}"
    return sha256_prefix(payload, length=16)
```

`{"timeout": 5, "target": "tests/test_flaky.py"}` 与 `{"target": "tests/test_flaky.py", "timeout": 5}` 会折叠到同一个摘要 `3d94966e...`。

### 2.2 熔断器、退避与恢复提示注入

`LoopBreaker.run_trace()` 会在**实际执行前**同时检查**重复失败上限**与**累计 Token 预算**：

```python
if failure_counts[fp] >= self.max_identical_failures:
    stopped = True
    stop_reason = f"circuit_open:identical_failure_limit:{tool}"
    hints.append(
        f"Blocked repeated failing call to '{tool}' (fp={fp[:8]}). "
        "Inspect previous error output, change arguments, or pivot to another tool."
    )
    break

if cumulative_tokens + step_tokens > self.token_budget:
    stopped = True
    stop_reason = "circuit_open:token_budget_exceeded"
    hints.append(...)
    break
```

有界指数退避避免瞬间打爆外部服务：

```python
def _compute_backoff(self, repeat_count: int) -> float:
    return min(self.max_backoff_sec, self.base_backoff_sec * (2 ** max(0, repeat_count - 1)))
```

当 `base_backoff_sec=0.5`、`max_backoff_sec=8.0` 时，第 1、2 次失败分别给出 `[0.5, 1.0]` 秒退避。线上多并发请求建议额外叠加 `±20%` 随机抖动（jitter）防止惊群重试。

### 2.3 真实 `LoopBreaker` 输出样本

直接来自 `run_loop_breaker_ablation()` 在 `fixtures/loop_trace.json` 上的结果：

```json
{
  "total_calls": 3,
  "failed_calls": 2,
  "wasted_calls": 1,
  "wasted_tokens": 57,
  "stopped_by_breaker": true,
  "stop_reason": "circuit_open:identical_failure_limit:run_pytest",
  "backoff_schedule_sec": [0.5, 1.0],
  "recovery_hints": [
    "Repeated error detected for 'run_pytest' (2x). Next identical attempt will be blocked.",
    "Blocked repeated failing call to 'run_pytest' (fp=3d94966e). Inspect previous error output, change arguments, or pivot to another tool."
  ]
}
```

注意**第一条提示是软警告**（第 2 次失败后提示“下次相同调用将被拦截”），给线上模型一次主动把 `timeout=5` 改成 `timeout=30` 的机会；第 3 次仍不改才硬阻断。

---

## 3. 四维正交预算控制

单靠 `max_turns=25` 两头不讨好：面对死循环太宽（第 25 轮前已烧掉几美元），面对大型合法重构又太紧。生产系统应同时维护**四个正交维度**：

| 预算维度 | 示例阈值 | 拦截的问题 | 触发动作 |
| :--- | :--- | :--- | :--- |
| **1. 单调用连续失败上限** | `max_identical_failures=2` | 死磕同一条失败调用 | 阻断调用并注入换策略提示 |
| **2. 累计 Token 预算** | `token_budget=2_000`（单子任务） | 慢速失控的高成本探索 | 汇总进度并请求人工缩小范围 |
| **3. 挂钟超时上限** | 单工具 `30s` / 会话 `15m` | 构建卡死、测试死锁、慢 HTTP | 终止子进程并返回部分日志 |
| **4. 无动作轮次占比** | `> 40%` 告警 | 纯空谈/等待空转（[arXiv:2607.22585](https://arxiv.org/abs/2607.22585)） | 强制发起具体工具调用或停机 |

*The Scaffold Effect in Coding Agents*（[arXiv:2607.22585](https://arxiv.org/abs/2607.22585)）指出，既未改文件也未发新命令的**无动作轮次（no-action turn）**同时是 Token 税和人类等待监督税。

---

## 4. 关键联动模式：修改文件后重置失败计数

想象 Agent 跑 `run_pytest(target="tests/test_billing.py")` 失败 → 修改 `src/billing/store.py` 修复 Bug → 立刻重跑完全相同的 `run_pytest(target="tests/test_billing.py")`。如果熔断器死板不重置，它会**直接拦死合法的修复后验证**！

看看 [`examples/mini_harness_agent.py`](../../examples/mini_harness_agent.py) 里的跨原语联动写法：

```python
def record_file_edit(self, rel_path: str) -> None:
    """只要工作区代码发生变更，就清空已缓存的测试失败计数。"""
    self.loop_breaker.reset_failure_counts()
    self.messages.append(
        {
            "id": f"edit_{len(self.messages)}",
            "role": "assistant",
            "files_modified": [rel_path],
            "content": f"Patched {rel_path}; resetting test loop failure counters.",
        }
    )
```

生产环境建议拆成两类桶：
- **随编辑失效的工具**（`pytest`、`mypy`、`ruff`、`build`）：相关源码改动即重置计数。
- **外部波动/网络工具**（`curl`、`http_get`、DB 探活）：不因本地改文件重置，改由退避与超时预算管控。

---

## 5. 确定性回放、恢复与分叉（JSONL Cassette 模式）

将每轮调用封装进只追加的 `.jsonl` 磁带文件，零 API 成本即可复现线上问题：

```json
{"turn":1,"tool":"fs_read_file","fp":"a91c4e21b70d33f1","args":{"path":"src/service.py"},"status":"ok","output_handle":null,"tokens":18}
{"turn":2,"tool":"run_pytest","fp":"3d94966e0a2f8b14","args":{"target":"tests/test_flaky.py","timeout":5},"status":"error","output_handle":"spill_aef24ec6440d","tokens":57}
{"turn":3,"tool":"edit_file","fp":"f02c91a3d8417e55","args":{"path":"src/service.py"},"status":"ok","reset_breakers":true,"tokens":42}
```

这一条只追加日志解锁三种高价值运维能力：

- **回放（Replay）：** 把历史 `output_handle` 喂给新 Harness PR，花真实 API 钱之前先验证浪费调用是否减少。
- **恢复（Resume）：** 遇限流或崩溃后，从最后一个已校验检查点续跑第 `k + 1` 轮。
- **分叉（Fork）：** 从第 `k` 轮分叉，在同一状态上 A/B 对比 `max_identical_failures=2` 与 `3`。

---

## 6. 亲手运行

```bash
python3 -c "from eval.runner import run_loop_breaker_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**预期输出（节选）：**

```json
{
  "events": 11,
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
    ]
  }
}
```

---

## 7. 2 分钟小实验（一行可跑）

在 `fixtures/loop_trace.json` 上直接对比 `max_identical_failures=2` 与 `3` 的浪费调用和退避序列：

```bash
python3 -c "import json; from fixtures.generate_fixtures import ensure_fixtures; from primitives import load_primitive; ensure_fixtures(); ev=json.load(open('fixtures/loop_trace.json'))['events']; B=load_primitive('05_loop_breaker','hardened').LoopBreaker; r2=B(max_identical_failures=2,token_budget=2000,base_backoff_sec=0.25,max_backoff_sec=4.0).run_trace(ev); r3=B(max_identical_failures=3,token_budget=2000,base_backoff_sec=0.25,max_backoff_sec=4.0).run_trace(ev); print('lim=2:', r2.wasted_calls, r2.backoff_schedule_sec); print('lim=3:', r3.wasted_calls, r3.backoff_schedule_sec)"
```

<details>
<summary>查看预期输出与结论解读</summary>

```text
lim=2: 1 [0.25, 0.5]
lim=3: 2 [0.25, 0.5, 1.0]
```

把上限从 `2` 调到 `3`，浪费调用直接翻倍（`1 → 2`）并多一次 `1.0s` 退避等待。阈值微调本质上就是在“偶发抖动容忍度”和“延迟/Token 止损”之间做权衡。

</details>

---

## 8. 何时不应过激熔断

- **合法只读轮询**（等待 CI 状态、容器健康检查、异步子 Agent 完成）本来就需要重复相同参数，应豁免或改用总超时控制。
- **瞬时 HTTP `429`/`503`：** 应按 `Retry-After` 退避重试，而不是当成逻辑错误直接打开熔断。
- **离线回放的诚实边界：** `fixtures/loop_trace.json` 中 `naive.recovered` 为 `True` 只是因为第 11 条恰好是 `timeout=30`。线上拦截后能否真正切到 `timeout=30`，取决于真实模型是否听懂恢复提示并换思路。

---

## 参考原语

- 可运行对比：[`primitives/05_loop_breaker/`](../../primitives/05_loop_breaker/README.zh-CN.md)（`NaiveRetryLoop` vs. `LoopBreaker`、`canonical_call_fingerprint`）。

## 本章自检清单

- [ ] 哈希去重前先规范化 JSON 参数（`sort_keys=True`）。
- [ ] 同时监控四维预算：重复失败次数、Token、挂钟超时与无动作轮次占比。
- [ ] 工作区源码发生修改时重置测试/Lint 失败计数。
- [ ] 在硬熔断前先发一次软警告提示。
- [ ] 写入包含 `fp`、`output_handle` 与 `stop_reason` 的只追加 JSONL Cassette 日志。

---
**上一章：** [← 04 — 子 Agent、异步与隔离](04-subagents-async-and-isolation.md) | **下一章：** [06 — 安全、权限与沙箱 →](06-security-permissions-and-sandboxing.md)
