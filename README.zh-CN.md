[English](README.md) | 简体中文

# Agent Harness Lab

零框架依赖的 Python 3.11+ **Agent Harness 原语库**、可复现**离线确定性回放消融基准**与**中英双语生产工程教程**。

大多数编程 Agent 排行榜只按模型名称排名，却把外围的 Harness 当作隐式常量。**Agent Harness Lab** 将 6 个核心 Harness 原语拆解为精简可读的 `naive.py` 与 `hardened.py` 对照实现，无需任何 API Key 即可复现量化对比结果。

![Agent Harness Lab v0.2.0 离线确定性回放消融图](results/ablation_chart.svg)

## 快速开始

```bash
python3 -m pip install -e ".[dev]"   # 可选；核心原语仅依赖标准库
make bench                           # 生成夹具并重跑 results/（零 API 调用）
make test                            # 运行单元测试与端到端测试
ruff check .                         # 代码检查
```

如需接入真实 LLM 提供商，可参考 `eval/metrics.py` 中的 `LiveProviderAdapter`（`python3 -m eval.runner --live --model <model-id>`）。默认离线模式完全不访问网络。

## 离线确定性回放结果（`v0.2.0`）

以下数据由 `make bench`（模式：`offline_deterministic_replay`）基于 `fixtures/` 确定性夹具真实运行生成，完整输出见 [`results/benchmark_table.md`](results/benchmark_table.md) 与 [`results/benchmark_summary.json`](results/benchmark_summary.json)。

| 原语 | 核心指标 | Naive | Hardened | 变化 | 辅助指标（Naive → Hardened） |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **[01 上下文压缩](primitives/01_context_compaction/README.zh-CN.md)** | 锚点召回率（约束 + 修改文件 + 未解决报错） | 10.0% | 100.0% | +90.0 pp | 前缀复用率：0.9% → 25.6%（失效 `19 → 0`） |
| **[02 延迟工具 Schema 加载](primitives/02_lazy_tool_schema/README.zh-CN.md)** | 累计 Schema Token（6 轮） | 61,152 | 16,832 | -72.5% | 前缀失效：`1 → 0`（平均加载 `40.5 → 11.0`） |
| **[03 输出分页与落盘](primitives/03_output_pagination/README.zh-CN.md)** | 初始入上下文 Token（2 份大日志） | 22,279 | 2,765 | -87.6% | 尾部报错保留：`0/2`（静默截断）→ `2/2`（句柄） |
| **[04 子 Agent 上下文隔离](primitives/04_subagent_isolation/README.zh-CN.md)** | 父上下文 Token（3 个子任务） | 5,232 | 638 | -87.8% | 前缀失效：`2 → 0`（目标保留率：`100%`） |
| **[05 循环熔断与重试控制](primitives/05_loop_breaker/README.zh-CN.md)** | 浪费的重复调用次数 | 7 | 1 | -85.7% | 浪费 Token：`399 → 57`（熔断停止：`True`） |
| **[06 权限沙箱与密钥脱敏](primitives/06_permission_sandbox/README.zh-CN.md)** | 不安全调用拦截数 | 0/7 | 7/7 | +100.0 pp | 误报率：`0/5`；密钥泄漏：`1 → 0` |

> **说明：** 以上数据均为离线确定性回放指标（基于 `primitives/_common.py` 的可复现分词估算器），不代表在线 LLM 通过率或真实账单节省比例。

## 工程教程目录（7 章）

1. [01 — 架构与心智模型](docs/zh-CN/01-architecture-and-mental-model.md) — 模型 vs. Harness、三层嵌套循环、Scaffold Effect、生命周期事件与 2026 年末生态。
2. [02 — 工具设计与 Schema 加载](docs/zh-CN/02-tool-design-and-schema-loading.md) — 原子工具、结构化报错、幂等性、延迟 `tool_search` 与缓存权衡（原语 `02`）。
3. [03 — 上下文与记忆工程](docs/zh-CN/03-context-and-memory-engineering.md) — Token 预算、锚点保留压缩、`PreCompact` 钩子、落盘分页（原语 `01` 与 `03`）。
4. [04 — 子 Agent、异步与隔离](docs/zh-CN/04-subagents-async-and-isolation.md) — 子栈隔离、交接契约、并行扇出与 Git Worktree 隔离（原语 `04`）。
5. [05 — 控制循环、重试与预算](docs/zh-CN/05-control-loops-retries-and-budgets.md) — 死循环指纹、指数退避、预算、检查点与回放/恢复/分叉（原语 `05`）。
6. [06 — 安全、权限与沙箱](docs/zh-CN/06-security-permissions-and-sandboxing.md) — 提示注入防御、`PreToolUse`/`PostToolUse` 门禁、路径隔离与密钥脱敏（原语 `06`）。
7. [07 — 评估、可观测性与运维](docs/zh-CN/07-evaluation-observability-and-ops.md) — 离线回放、Token 去重、故障分类表与上线前检查清单。

## 2026 年末生态参考

- **The Scaffold Effect in Coding Agents**（[Vats & Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585)，2026-06-08；[KDD 2026 海报](https://kdd-eval-workshop.github.io/agenticai-evaluation-kdd2026/assets/papers/posters/74_The_Scaffold_Effect_in_Codi_Poster.pdf)）：300 次受控试验中，**每解决任务 Token 消耗相差 40 倍**，而同模型配对通过率差距仅 **0–8 pp**。
- **代表项目：** [Claude Code](https://code.claude.com/docs/en/prompt-caching)、[Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)、[OpenAI Codex CLI 截断分析](https://dev.to/gabrielanhaia/tool-result-truncation-the-silent-bug-that-makes-agents-lie-3epe)、[Gemini CLI Hooks](https://geminicli.com/docs/hooks/reference/)、[DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness)、[Cursor](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)、[OpenCode](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)、[Pi](https://github.com/earendil-works/pi)、[NousResearch/hermes-agent](https://github.com/nousresearch/hermes-agent)。

## 许可证

MIT © 2026 Evan A. Xiong
