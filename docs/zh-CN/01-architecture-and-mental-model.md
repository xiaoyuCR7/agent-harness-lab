[English](../en/01-architecture-and-mental-model.md) | 简体中文

# 01 — 架构与心智模型

> **核心信条：** *智能来自模型，可靠性、成本与安全来自 Harness。*

> **本章你将学到：** 三层嵌套循环如何把模型推理与确定性基础设施解耦、KV-Cache 四层前缀分区怎么排、6 个原语如何真正装配进 [`examples/mini_harness_agent.py`](../../examples/mini_harness_agent.py)，以及 2026 年末主流编程 Harness 的架构取舍。  
> **跳过本章的典型症状：** 明明是缓存抖动、静默截断或提示词级安全失效，却反复怪“模型不够聪明”或盲目升级更贵的模型。

![Agent Harness 全景架构图 — 三层嵌套循环](../../assets/harness_architecture.svg)

---

## 1. 为什么 Harness 是一等工程变量

编程 Agent 从来不只是一组模型权重。完全相同的模型权重，套上两套不同的脚手架（Harness），最终在成本、延迟与可靠性上会表现出截然不同的结果。

在论文 *The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation*（[Naman Vats & Oleg Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585)，2026-06-08；[HTML 全文](https://arxiv.org/html/2607.22585v1)）中：

- 在 **300 次受控实验**（3 套开源 Harness × 2 款模型 × 50 道 Terminal-Bench Pro 任务）里，**每解决一题消耗的 Token 相差高达 40 倍**，而同模型配对通过率差异仅在 **0–8 pp**。
- 失败指纹高度绑定 **Harness** 而非模型：有的框架频繁卡在纯推理空转，有的撞上验证/轮次上限，还有的滑入无动作等待循环。
- 论文同时引用了 **Terminal-Bench 2.0**（Merrill 等，2026）：Claude Opus 4.5 在不同 Harness 下得分为 **52.1% vs. 57.8%（+5.7 pp）**，输入 Token 却相差 **65 倍（256.9M vs. 3.9M）**。

所以只列模型名字的排行榜是不完整的。生产系统的真实评估单元永远是组合体：

```text
系统质量 = f(模型权重, Harness 机制, 任务分布, 预算策略)
```

这给了工程师极高的杠杆率：换更贵的前沿模型通常只能微调通过率并抬高单价，而在同一模型权重上修好缓存卫生、截断分页、循环熔断与子 Agent 隔离，往往能直接砍掉 **5×–10×** 的 Token 浪费。

---

## 2. 三层嵌套循环

所有成熟的编程 Agent 运行时都可以拆解为三层嵌套循环，各自拥有不同的状态生命周期与故障特征：

```text
+---------------------------------------------------------------------------+
| Meta Loop（评估、遥测与发布门禁）                                          |
|  - 离线回放夹具（fixtures/）、CI 回归检查、成本与故障仪表盘                 |
|  +---------------------------------------------------------------------+  |
|  | Outer Loop（任务与会话编排）                                         |  |
|  |  - [01] 锚点保留压缩与 PreCompact 钩子                               |  |
|  |  - [04] 并行隔离子 Agent 栈 + git worktree 写入隔离                  |  |
|  |  - [05] LoopBreaker 指纹、退避、预算与修改后重置计数                  |  |
|  |  +---------------------------------------------------------------+  |  |
|  |  | Inner Loop（单轮执行）                                         |  |  |
|  |  |  [02] 冻结前缀 + 延迟 tool_search                              |  |  |
|  |  |    -> 模型推理 -> [06] PreToolUse 门禁（shlex argv + 路径）     |  |  |
|  |  |    -> 工具执行（OS 沙箱）-> [03] 落盘分页 + [06] 密钥脱敏       |  |  |
|  |  +---------------------------------------------------------------+  |  |
|  +---------------------------------------------------------------------+  |
+---------------------------------------------------------------------------+
```

### 故障归因矩阵：先定位哪一层，再动手改代码

不要一遇到问题就往系统提示词里塞十行大写的 `IMPORTANT`：

| 线上现象 | 常见误判 | 真实层级 | 确定性修复 |
| :--- | :--- | :--- | :--- |
| 第 18 轮忘了“禁止新增依赖” | “模型不听指令” | Outer Loop（`01`） | 结构化 `<compaction_checkpoint>` 重水合 |
| 每轮白付 1 万 Token 工具定义 | “API 定价太贵” | Inner Loop（`02`） | 延迟 `tool_search` + 少量常驻核心工具 |
| 测试崩溃后模型坚称全部通过 | “模型产生幻觉” | Inner Loop（`03`） | 首尾预览 + 显式截断标记与落盘句柄 |
| 扫完 3 个模块主线程就爆窗口 | “需要 1M 上下文模型” | Outer Loop（`04`） | 隔离子栈 + 有界结构化交接 JSON |
| 同一 `pytest` 连续失败 9 次 | “模型太固执” | Outer Loop（`05`） | 规范化 JSON 哈希 + 熔断 + 编辑后重置 |
| 间接提示注入跑通 `cat /etc/shadow` | “再多加几句安全警告” | Inner Loop（`06`） | `shlex` argv 门禁 + OS 沙箱 + 输出脱敏 |
| 改了两行提示词账单翻倍 | “今天服务商变慢了” | Meta Loop（`eval/`） | CI 离线确定性回放对比门禁 |

---

## 3. Prompt 布局与字节级 KV-Cache 四分区

LLM 的 Prompt Caching 只有当连续请求的**开头部分字节完全一致**时才能复用 KV 注意力状态。哪怕顶部多了一个时间戳、随机请求 ID 或未排序的工具字典键，后面整段都会被迫重算。

```text
+------------------------------------------------------------------+
| Zone 1: 冻结系统提示词与仓库规则（CLAUDE.md / AGENTS.md）          | <- 极少变化
+------------------------------------------------------------------+
| Zone 2: 常驻核心工具 Schema（tool_search + 3–5 个高频工具）        | <- 必须 sort_keys=True
+------------------------------------------------------------------+
| Zone 3: 对话历史与追加式工具引用                                   | <- 单调追加
|         （按需发现的工具 Schema + subagent_handoff JSON）          |
+------------------------------------------------------------------+
| Zone 4: 易变轮次尾注（timestamp、request_id、实时 git status）     | <- 每轮变化
+------------------------------------------------------------------+
         缓存边界：Zone 1/2 的任何改动都会击穿 Zone 1–4！
```

对比 `primitives/01_context_compaction/naive.py` 与 `hardened.py` 的真实差异：

```python
# Naive（每轮都在顶部插入易变元数据，100% 击穿缓存前缀）
header = f"[{meta_line}]\n{self.system_prompt}"

# Hardened（静态前缀字节冻结，易变元数据统一追加到尾部）
dynamic_tail_messages = list(messages)
if turn_metadata:
    meta_line = " | ".join(f"{k}={v}" for k, v in sorted(turn_metadata.items()))
    dynamic_tail_messages.append({"role": "system_note", "content": f"[meta] {meta_line}"})
```

在 `v0.3.0` 离线确定性回放（`fixtures/refactoring_session.json`）中，仅把元数据从 Zone 1 挪到 Zone 4 就彻底消除了全部 **19** 次前缀失效（`19 → 0`），前缀复用率从 **1.1% 升至 33.9%**。

---

## 4. 生命周期事件与跨产品 Hook 映射

主流 Harness 通过确定性 Hook 在代码层实施策略。注意不同产品的命名与阻断能力并不相同：

| 生命周期节点 | Claude Code | Gemini CLI（[参考](https://geminicli.com/docs/hooks/reference/)） | 确定性职责 |
| :--- | :--- | :--- | :--- |
| 会话启动 | `SessionStart` | `SessionStart` | 冻结系统提示词、常驻工具与工作区根目录 |
| 工具执行前 | `PreToolUse` | `BeforeTool` | 路径边界、`shlex` argv 门禁、熔断检查（Gemini CLI 退出码 `2` 阻断） |
| 工具执行后 | `PostToolUse` | `AfterTool` | 密钥脱敏、首尾截断与落盘句柄生成 |
| 上下文压缩前 | `PreCompact` | `PreCompress` *（仅通知）* | 持久化原始对话并提取锚点（Gemini CLI 无法阻断压缩） |
| 回合 / 会话结束 | `Stop` | `AfterAgent` / `SessionEnd` | 校验测试门禁、交接契约与审计日志 |

> **文档说明：** Gemini CLI Hook 参考更新于 2026-12-09（免费版 / Google One 用户已于 2026-06-18 迁移至 Antigravity CLI）。接入具体框架时务必核对阻断语义，不要默认假设 `PreCompress` 可以拦截压缩。

---

## 5. 串联全部 6 个原语：`MiniHarnessAgent` 代码导读

打开 [`examples/mini_harness_agent.py`](../../examples/mini_harness_agent.py)。它不再是孤立的函数演示，而是把 6 个原语真正装配进了同一套账务幂等性修复循环：

```python
class MiniHarnessAgent:
    def __init__(self, workspace_root: Path | str, spill_dir: Path | str) -> None:
        self.compactor = c_mod.HardenedCompactor(SYSTEM_PROMPT, token_budget=600, keep_last_n=4)
        self.registry = t_mod.HardenedToolRegistry(
            tools=catalog, pinned_names={"fs_read_file"}, default_limit=3
        )
        self.output_handler = o_mod.HardenedOutputHandler(spill_dir=spill_dir)
        self.subagent_runner = s_mod.IsolatedSubagentRunner(...)
        self.loop_breaker = l_mod.LoopBreaker(max_identical_failures=2, token_budget=2_000)
        self.sandbox = p_mod.PermissionSandbox(workspace_root=self.workspace_root)
```

让系统真正运转起来的关键在于**三个跨原语联动细节**：

1. **编辑联动重置熔断（`05` + 文件修改）：** 调用 `agent.record_file_edit("src/billing/store.py")` 会触发 `self.loop_breaker.reset_failure_counts()`，保证修复代码后重跑 `pytest` 不会被熔断器误拦，同时保留累计 Token 预算。
2. **落盘句柄进入压缩（`03` + `01`）：** 只有带 `handle=spill_aef24ec6440d` 和 `next_cursor=MjA` 的有界预览会写入对话历史，避免一份 27 KB 测试日志提前触发压缩挤掉早期约束。
3. **先脱敏再入栈（`06` + `01`）：** `OPENAI_API_KEY=[REDACTED_SECRET]` 在输出进入 `h_messages` *之前*完成替换，防止凭证混入历史和压缩检查点。

---

## 6. 2026 年末主流产品生态对比矩阵

本仓库的每一项工程设计都能在真实生产系统中找到对应（已核实来源）：

| 系统 | 核心 Harness 特点 | 已核实的关键实现细节 |
| :--- | :--- | :--- |
| **Claude Code** | 分层前缀缓存 + 延迟 Tool Search | 订阅额度内主对话 `1h` TTL；API/云平台/超额与子 Agent 默认 `5m`（[缓存文档](https://code.claude.com/docs/en/prompt-caching)） |
| **Anthropic Tool Search** | `defer_loading: true`（`bm25` / `regex`） | 延迟定义退出的是*模型上下文窗口*，而非 HTTP 请求体（[官方文档](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)） |
| **OpenAI Codex CLI** | `AGENTS.md` + Shell 沙箱 + 有界输出 | **256 行或 10 KiB**（先到为准），首尾保留 128 + 128 行（[`openai/codex#6426`](https://github.com/openai/codex/issues/6426)） |
| **Gemini CLI** | stdin/stdout JSON Hook 生命周期 | 退出码 `2` 阻断 `BeforeTool`；`PreCompress` 为异步只读通知（[Hooks 文档](https://geminicli.com/docs/hooks/reference/)） |
| **Cursor** | 超大 MCP 响应落盘工作区文件 | 返回文件路径指针，长描述附加 `... [truncated]`（[官方论坛](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)） |
| **OpenCode** | Active Skill Ledger 模式 | 跨压缩保留 `<active_skills>` 简短摘要头（[文章](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)） |
| **DeepSeek Harness (`dsh`)** | 插件化运行时（`v0.3.0-rc.x`） | TypeScript + Cordis“万物皆插件”架构（[GitHub](https://github.com/deepseek-ai/deepseek-harness)） |
| **Pi** | 极简可扩展内核 | 刻意不内置子 Agent、Plan 模式与权限系统，推荐外部容器/微虚拟机隔离（[GitHub](https://github.com/earendil-works/pi)） |
| **Hermes Agent** | 自演化评估闭环 | 配套 `hermes-agent-self-evolution` 基于留出集迭代技能与提示词（[GitHub](https://github.com/nousresearch/hermes-agent)） |

---

## 6.5 快速决策树：应该先引入哪一个原语？

```text
从最简循环起步（Model + 2–3 个强类型工具 + shell=False）
  |-- 工具 Schema > 2,000 tok/轮？           --> 引入 [02] 延迟 tool_search
  |-- 工具输出出现 > 256 行 / 10 KB？        --> 引入 [03] 落盘分页 + 首尾预览
  |-- 长会话裁剪后忘记早期约束？             --> 引入 [01] 结构化检查点
  |-- 噪声扫描撑爆父线程上下文？             --> 引入 [04] 隔离子栈 + 交接包
  |-- 同一失败调用重复重试 3 次以上？        --> 引入 [05] 规范化哈希熔断器
  |-- 需要运行不可信仓库/PR 代码？           --> 引入 [06] shlex 门禁 + Docker/bwrap
```

每次只引入一个原语并用 `make bench` 验证，确保每层复杂度都在解决真实测出来的瓶颈。

---

## 7. 亲手运行

立即运行串联了全部 6 个原语的终端对照演示（零 API Key、仅标准库）：

```bash
python3 examples/mini_harness_agent.py --compare --no-color
```

**真实输出（节选）：**

```text
=== Agent Harness Lab v0.3.0 — Integrated 6-Primitive Demo (Offline) ===
Scenario: billing idempotency bugfix (0 API calls, stdlib only)

Check                                     Naive           Hardened
------------------------------------------------------------------
01 Constraint recall                       0.0%             100.0%
02 Turn schema tokens                    10,117              1,219
03 Log preview tokens                     3,784              1,130
03 Tail FAILED visible                    False               True
04 Parent subtask tokens                  1,771                283
05 Edit resets loop guard      n/a (blind loop)               True
06 Unsafe calls blocked                     0/2                2/2
06 Leaked secrets                             1                  0
```

也可以直接运行 `make bench`，它会在生成 `results/` 报告后直接在终端打印 6 个原语的汇总对比表。

---

## 8. 2 分钟小实验（一行可跑）

复制执行下面这行命令，亲眼核对：哪个原语**故意多花了 Token** 来换取可靠性，以及 `04` 和 `06` 在 `v0.3.0` 中的诚实指标：

```bash
python3 -c "import json; d=json.load(open('results/benchmark_summary.json'))['primitives']; print('01_delta_tok:', d['01_context_compaction']['hardened']['final_tokens']-d['01_context_compaction']['naive']['final_tokens'], '04_inval:', d['04_subagent_isolation']['naive']['prefix_invalidations'], '->', d['04_subagent_isolation']['hardened']['prefix_invalidations'], '06_os_only:', d['06_permission_sandbox']['hardened']['os_sandbox_required_caught'], '/', d['06_permission_sandbox']['hardened']['os_sandbox_required_total'])"
```

<details>
<summary>查看预期输出与结论解读</summary>

```text
01_delta_tok: 181 04_inval: 0 -> 0 06_os_only: 0 / 1
```

- `01` 故意多花 `+181` 个可控 Token（`773 → 954`）维护 `<compaction_checkpoint>`，而不是静默忘掉规则（召回率 `10.0% → 100.0%`）。
- `04` 诚实地报告 `0 -> 0` 前缀失效（已移除 `naive.py` 里的稻草人 `[turns=N]` 写法）；真实收益是把父上下文压到 `5,232 → 638` Token 并消除 `@2,500` 处的 `2` 次预算溢出。
- `06` 拦截了 `9/9` 命令层危险调用，同时坦诚保留 `0/1` 需靠 OS/容器沙箱隔离的威胁。

</details>

---

## 9. 何时不应过度设计 Harness

简单的事情保持简单。遇到以下场景时，不要强上子 Agent、延迟 `tool_search` 和多轮压缩：

- 只有 1–3 个固定只读工具的一次性 CLI 脚本或单轮问答工具。
- 远低于上下文预算 50% 的短会话任务。
- 分支逻辑完全确定的数据流水线（直接写 Python 函数，别包 Agent 循环）。

只有当离线回放或线上 Trace **实测暴露**了上下文膨胀、缓存抖动、尾部丢失、死循环或越权风险时，再按需引入对应原语。

---

## 本章自检清单

- [ ] 永远把 **模型 + Harness** 作为整体评估，而不是只报模型名字。
- [ ] 改系统提示词前，先把故障归因到 Inner、Outer 或 Meta Loop。
- [ ] 严守 Zone 1–2 字节级不可变与键序规范，易变元数据全部放进 Zone 4。
- [ ] 把超时、截断、审批与脱敏写进确定性代码 Hook，不依赖口头警告。
- [ ] 报告结果时同时呈现权衡代价与能力边界（如 `+181` 检查点开销、`0/1` OS 级威胁）。

---
**首页：** [README](../../README.zh-CN.md) | **下一章：** [02 — 工具设计与 Schema 加载 →](02-tool-design-and-schema-loading.md)
