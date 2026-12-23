[English](../en/04-subagents-async-and-isolation.md) | 简体中文

# 04 — 子 Agent、异步与隔离

> **核心信条：** *让子任务在隔离栈里放开探索，只把有界事实交回父线程。*

> **本章你将学到：** 不用稻草人技巧也能看清子 Agent 隔离的真实收益、如何用 `ThreadPoolExecutor` 并发扇出并保持合并顺序确定、如何在生产环境中用 `git worktree` 安全并发写入，以及 Claude Code `5m` 子 Agent TTL 的成本账。  
> **跳过本章的典型症状：** 3 次探索性扫描往父线程倾倒 `4,128` Token 的 grep 噪声，连续两次撑爆工作预算，把真正目标淹没在日志里。

---

## 1. 真正的问题（去掉稻草人对比）

批评单线程全量堆积，**绝不应该**靠人为往 system prompt 里塞 `[turns=N]` 制造假缓存失效。在 `v0.3.0` 中，Naive 与 Hardened 都保持 `parent_system_prompt` 严格冻结（前缀失效均为 `0 → 0`！）。

单线程全量堆积的真实工程灾难是这三条：

1. **父上下文膨胀并超预算：** 3 个 12 步扫描子任务直接把 **5,232 Token（`40` 条消息）**塞进父线程，在 `2,500`-Token 工作预算下连续溢出 **2 次**（`budget_overflows: 2 → 0`）。
2. **信噪比崩塌：** 有用决策信息在 Naive 历史里仅占 **1.1%**（`signal_ratio: 0.0109`），而在仅保留目标与有界交接包的 Hardened 线程中高达 **64.6%**（`0.6458`）。
3. **串行耗时与工作区冲突：** 彼此独立的审计任务被迫串行排队；而一旦并发*写入*共享同一个目录，就会立刻踩踏文件和 `.git/index.lock`。

```text
父线程（冻结系统前缀 + 目标 + 硬约束）
   |
   +--> 线程 1：子 Agent A（临时栈，wt-auth-01） ---> 交接 JSON（summary <= 240 字符）
   +--> 线程 2：子 Agent B（临时栈，wt-db-02）   ---> 交接 JSON（summary <= 240 字符）
   +--> 线程 3：子 Agent C（临时栈，wt-http-03） ---> 交接 JSON（summary <= 240 字符）
   |
   v
确定性按序合并 -> 父线程仅 4 条消息（638 tok）| 丢弃 4,128 个原始子任务噪声 tok
```

---

## 2. 有界结构化交接契约

绝不要让子 Agent 返回一大段无约束的散文。用硬上限契约规范交接（见 [`primitives/04_subagent_isolation/hardened.py`](../../primitives/04_subagent_isolation/hardened.py) 的 `SubagentHandoff`）：

```python
@dataclass(frozen=True)
class SubagentHandoff:
    task: str
    status: str  # "ok" | "partial" | "blocked"
    summary: str  # 硬上限 MAX_SUMMARY_CHARS (240)
    files_touched: list[str]  # 去重且上限 MAX_HANDOFF_ITEMS (6)
    open_errors: list[str]  # 仅未解决报错，上限 6
    verification: str  # 硬上限 160 字符
    worktree_id: str | None = None
    child_tokens_spent: int = 0  # 供日志计费统计，不回填父上下文 JSON
```

### 真实交接 JSON 样本（`audit_auth_routes`）

直接由 `IsolatedSubagentRunner.run_subtasks_parallel(...)` 在 `fixtures/subagent_tasks.json` 上产出：

```json
{
  "task": "audit_auth_routes",
  "status": "ok",
  "summary": "Confirmed JWT expiry validation runs on all write endpoints; added missing clock skew guard.",
  "files_touched": [
    "src/auth/routes.py",
    "src/auth/middleware.py"
  ],
  "open_errors": [],
  "verification": "pytest tests/auth -q -> 42 passed",
  "worktree_id": "wt-auth-01"
}
```

注意 `child_tokens_spent` 只保留在 Python 对象里供可观测日志消费，`to_dict()` 会把它排除在注入父线程的 JSON 之外。

---

## 3. 代码逐行剖析：诚实基线与并行扇出

### 3.1 去掉稻草人写法（`naive.py`）

在 `v0.3.0` 中，[`primitives/04_subagent_isolation/naive.py`](../../primitives/04_subagent_isolation/naive.py) 不再伪造前缀失效，而是诚实记录真实的预算溢出：

```python
def to_cache_parts(self) -> tuple[str, str]:
    """诚实返回 (static_prefix, dynamic_suffix)，不做稻草人式前缀破坏。"""
    return self.parent_system_prompt, json_dumps_canonical(self.messages)


# run_subtask 内部：
if self._current_parent_tokens() > self.parent_token_budget:
    self._budget_overflows += 1
```

### 3.2 `ThreadPoolExecutor` 并发扇出 + 确定性合并（`hardened.py`）

如果让工作线程谁先跑完就先往 `self.parent_messages` 追加，消息顺序就会随调度抖动——同时破坏可复现性与 KV-Cache 稳定性！因此 `IsolatedSubagentRunner` 将**纯子任务执行**与**父线程按序合并**彻底拆分：

```python
def run_subtasks_parallel(
    self, subtasks: list[dict[str, Any]], max_workers: int = 3
) -> list[SubagentHandoff]:
    """并发扇出隔离子任务，并严格按输入顺序合并交接包。"""
    if not subtasks:
        return []
    workers = max(1, min(max_workers, len(subtasks)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        # executor.map 保证无论线程完成先后，结果顺序始终与输入一致！
        ordered_handoffs = list(executor.map(self._execute_child_subtask, subtasks))
    for handoff in ordered_handoffs:
        self._record_handoff(handoff)
    return ordered_handoffs
```

由于 `_execute_child_subtask` 不修改任何父线程共享状态，并发执行产出的 `handoff_packets` 和 `parent_tokens` 与串行完全字节一致（`parallel_order_deterministic: true`）。

---

## 4. 生产级 `git worktree` 隔离实战手册

消息栈隔离解决**上下文污染**，而 **`git worktree`** 解决并发写入时的**文件系统碰撞**：

```bash
# 1. 为每个并发写代码的子 Agent 创建独立 worktree 与分支
git worktree add -b agent/wt-auth-01 ../wt-auth-01 main
git worktree add -b agent/wt-db-02   ../wt-db-02   main

# 2. 各子 Agent 仅在自己的工作目录内修改并跑单测
(cd ../wt-auth-01 && pytest tests/auth -q)
(cd ../wt-db-02   && pytest tests/db -q)

# 3. 父线程审阅交接包后合并已验证分支
git merge --no-ff agent/wt-auth-01
git merge --no-ff agent/wt-db-02

# 4. 务必清理 worktree 并 prune 残留管理记录
git worktree remove ../wt-auth-01
git worktree remove ../wt-db-02
git worktree prune
```

### 三个真实踩坑点

1. **未跟踪的 `.env` / 虚拟环境不会自动复制：** 用只读配置或独立环境，切勿把生产密钥拷贝进临时 worktree，也别在共享 venv 上并发跑 `pip install`。
2. **同一分支不能同时检出两次：** 务必给每个子任务分配唯一分支名（`agent/<worktree_id>`）。
3. **崩溃残留清理：** 用 `try ... finally` 包裹执行，并在启动时定期 `git worktree prune`，防止异常中断堆积大量构建缓存。

---

## 5. 子 Agent 的 Prompt Cache TTL 成本账

启动子 Agent **不是免费午餐**：每个子栈都要重新付一次冷启动系统提示词费用。在 Claude Code 中，**子 Agent 默认使用 `5m` 缓存 TTL**，而订阅额度内主对话为 **`1h`**（[提示词缓存文档](https://code.claude.com/docs/en/prompt-caching)）。

粗略回本公式：

```text
当满足以下条件时值得拆分给子 Agent：
  隔离掉的原始探索 Token × 父线程剩余轮次数  >  子 Agent 冷启动 Token

以本仓库夹具为例：
  3 个子任务隔离 4,128 原始 Token；假设父线程后续还有 10 轮交互，
  单线程要多付约 41,280 输入 Token，而 3 份交接包合计仅 ~638 Token！
```

同时还能省下大量人工 Review 时间：精炼的 `files_touched` + `verification` 让你几秒内就能决定是否合并分支。

---

## 6. 实测对比（`v0.3.0` 诚实基线）

| 指标（3 子任务，`budget=2,500`） | Naive（单线程） | Hardened（并行隔离） | 变化 |
| :--- | ---: | ---: | ---: |
| 父上下文 Token | `5,232` | **`638`** | **-87.8%** |
| 父线程消息数 | `40` | **`4`** | `-90.0%` |
| 预算溢出次数（`> 2,500` tok） | `2` | **`0`** | `-2` |
| 信噪比（`signal / parent_tokens`） | `1.1%` | **`64.6%`** | `+63.5 pp` |
| 前缀失效（诚实口径，无稻草人） | `0` | `0` | `0` |
| 缓存前缀复用率 | `50.1%` | **`54.0%`** | `+3.9 pp` |
| 目标与约束保留率 | `100%` | `100%` | — |
| 并行合并顺序确定性 | n/a | **`True`** | — |

---

## 7. 亲手运行

```bash
python3 -c "from eval.runner import run_subagent_isolation_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**预期输出（节选）：**

```json
{
  "subtasks": 3,
  "parent_token_budget": 2500,
  "raw_child_tokens": 4128,
  "parallel_order_deterministic": true,
  "naive": {
    "parent_tokens": 5232,
    "parent_message_count": 40,
    "budget_overflows": 2,
    "signal_ratio": 0.0109,
    "cache_prefix_reuse_ratio": 0.5006,
    "prefix_invalidations": 0,
    "goal_retention": 1.0
  },
  "hardened": {
    "parent_tokens": 638,
    "parent_message_count": 4,
    "handoff_count": 3,
    "budget_overflows": 0,
    "signal_ratio": 0.6458,
    "cache_prefix_reuse_ratio": 0.54,
    "prefix_invalidations": 0,
    "goal_retention": 1.0
  }
}
```

---

## 8. 2 分钟小实验（一行可跑）

往 `IsolatedSubagentRunner` 喂入一个含 500 行原始输出的子任务，验证 `len(runner.snapshot().parent_messages)` 只增加 **1** 条交接消息：

```bash
python3 -c "from primitives import load_primitive; R=load_primitive('04_subagent_isolation','hardened').IsolatedSubagentRunner; r=R('sys','goal',['keep green']); b=len(r.snapshot().parent_messages); ho=r.run_subtask({'name':'big_scan','summary':'Found 1 bottleneck','steps':[{'role':'tool','content':f'grep row {i}'} for i in range(500)]}); s=r.snapshot(); print('msgs:', b, '->', len(s.parent_messages), 'parent_tok:', s.parent_tokens, 'child_tok_discarded:', ho.child_tokens_spent)"
```

<details>
<summary>查看预期输出与结论解读</summary>

```text
msgs: 1 -> 2 parent_tok: 68 child_tok_discarded: 1500
```

全部 `1,500` Token 的原始 grep 输出都随临时子栈丢弃，父线程只新增 **1** 条紧凑交接包（连系统提示词与目标总共仅 `68` Token）。

</details>

---

## 9. 何时不应使用子 Agent

- **高度耦合的顺序修改：** 如果第 2 步强依赖第 1 步 diff 的逐行细节，240 字摘要会丢掉关键信息。
- **极小的单文件读取：** 启动子栈的冷启动费用高于直接内联读 30 行代码。像 [Pi](https://github.com/earendil-works/pi) 这样的极简框架就因此默认不内置子 Agent。

---

## 参考原语

- 可运行对比：[`primitives/04_subagent_isolation/`](../../primitives/04_subagent_isolation/README.zh-CN.md)（`NaiveSingleThreadRunner` vs. `IsolatedSubagentRunner`）。

## 本章自检清单

- [ ] 显式把父目标与硬约束传入每个子栈。
- [ ] 注入父线程前对 `SubagentHandoff` 执行硬字符数/条目上限截断。
- [ ] 并发 `ThreadPoolExecutor` 结果必须按输入顺序确定性合并。
- [ ] 每个并发写子 Agent 必须分配独立 `git worktree` 与分支。
- [ ] 保持父系统前缀字节一致，用预算溢出与信噪比做诚实评估。

---
**上一章：** [← 03 — 上下文与记忆工程](03-context-and-memory-engineering.md) | **下一章：** [05 — 控制循环、重试与预算 →](05-control-loops-retries-and-budgets.md)
