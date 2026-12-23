[English](README.md) | 简体中文

# Agent Harness Lab

零框架依赖的 Python 3.11+ **Agent Harness 原语与量化消融实验库**。

大多数编程 Agent 排行榜只按模型名称排名，却把外围的 Harness（上下文压缩、工具 Schema 加载、输出截断、生命周期 Hook 与沙箱边界）当作隐式常量。**Agent Harness Lab** 将核心 Harness 原语拆解为精简、可读的 `naive.py` 与 `hardened.py` 对照实现，并在无需任何 API Key 的情况下复现量化消融结果。

![Agent Harness Lab v0.1.0 离线确定性回放消融图](results/ablation_chart.svg)

## 快速开始

```bash
python3 -m pip install -e ".[dev]"   # 可选；核心原语仅依赖标准库
make bench                           # 零 API 调用，重新生成 results/
pytest -q                            # 运行单元测试与端到端测试
ruff check .                         # 代码检查
```

如需接入真实 LLM 提供商进行在线实验，可参考 `eval/metrics.py` 中的 `LiveProviderAdapter` 适配器存根（`python3 -m eval.runner --live --model <model-id>`）。默认离线模式完全不访问网络。

## 离线确定性回放结果（`v0.1.0`）

以下数据由 `make bench`（模式：`offline_deterministic_replay`）基于 `fixtures/` 内的确定性夹具真实运行生成，完整输出见 [`results/benchmark_table.md`](results/benchmark_table.md) 与 [`results/benchmark_summary.json`](results/benchmark_summary.json)。

| 原语 | 核心指标 | Naive | Hardened | 变化 | 辅助指标（Naive → Hardened） |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **[01 上下文压缩](primitives/01_context_compaction/)** | 锚点召回率（约束 + 修改文件 + 未解决报错） | 10.0% | 100.0% | +90.0 pp | 缓存前缀复用率：0.9% → 25.6%（失效次数 `19 → 0`） |
| **[02 延迟工具 Schema 加载](primitives/02_lazy_tool_schema/)** | 累计 Schema Token（6 轮） | 61,152 | 16,832 | -72.5% | 前缀失效次数：`1 → 0`（平均加载 `41.0 → 11.0` 个工具） |
| **[03 输出分页与落盘](primitives/03_output_pagination/)** | 初始入上下文 Token（2 份大日志） | 22,279 | 2,765 | -87.6% | 尾部报错保留：`0/2`（静默截断）→ `2/2`（带句柄预览） |

**数据中呈现的真实工程权衡：**
- **01 上下文压缩**：为了完整保留约束、已改文件、未解决报错与活跃技能 ID，最终 Token 从 `968` 增至 `1,149`（`+181`），同时彻底消除了由动态头部元数据引发的 `19` 次前缀失效。
- **02 延迟工具 Schema 加载**：累计 Schema Token 下降 `72.5%`，并消除会话中途接入动态工具导致的前缀失效（`1 → 0`）。由于 Naive 每轮都重复发送庞大的全量工具目录，其*前缀复用比例*（`83.1%`）反而高于 Hardened（`75.2%`），这正好说明必须同时衡量**总 Token** 与 **前缀稳定性**。
- **03 输出分页与落盘**：将原始 `58,493` 字节（`757` 行）的日志压缩为 `7,115` 字节的首尾预览，保留了静默 `10 KiB` 截断丢失的 `2/2` 尾部报错，并通过游标分页成功找回 `2/2` 埋藏在日志中部的根因行。

> **说明：** 以上数字均为离线确定性回放指标（基于 `primitives/_common.py` 的可复现分词估算器），不代表在线 LLM 通过率或真实账单节省比例。

## 2026 年末 Harness 生态参考

`v0.1.0` 中的设计模式直接借鉴了 2026 年的研究与主流 Harness 工程实践：

- **The Scaffold Effect in Coding Agents**（[Vats & Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585)，2026 年 6 月 8 日提交；[KDD 2026 Workshop 海报](https://kdd-eval-workshop.github.io/agenticai-evaluation-kdd2026/assets/papers/posters/74_The_Scaffold_Effect_in_Codi_Poster.pdf)）：在 300 次受控试验（3 个 Harness × 2 个模型 × 50 个 Terminal-Bench Pro 任务）中，同一模型的**每解决任务 Token 消耗相差 40 倍**，而配对通过率差距仅 **0–8 pp**；文中还引用 Terminal-Bench 2.0（Merrill et al., 2026），同一模型在不同 Harness 下为 52.1% vs. 57.8%，输入 Token 差距达 **65 倍**（256.9M vs. 3.9M）。

| Harness / 项目 | 2026 年末代表性机制 | 参考来源 |
| :--- | :--- | :--- |
| **Claude Code** | 分层前缀缓存、`tool_search`（`bm25` / `regex`）+ `defer_loading: true`、5 分钟/1 小时缓存 TTL、MCP 持久化输出上限 500k 字符。 | [Prompt Caching Docs](https://code.claude.com/docs/en/prompt-caching)、[Tool Search Docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)（2026-12） |
| **OpenAI Codex CLI** | `AGENTS.md` 指令层、Shell 层沙箱与审批边界、`10 KiB` / `256 行` 首尾截断默认值。 | [Truncation Analysis](https://dev.to/gabrielanhaia/tool-result-truncation-the-silent-bug-that-makes-agents-lie-3epe)（2026-05）、[架构综述](https://priyankavergadia.substack.com/p/the-12-parts-of-a-production-agent)（2026-12） |
| **Gemini CLI** | JSON stdin/stdout Hook 生命周期（退出码 `2` 阻断）、压缩前 `PreCompress` Hook、较高默认截断阈值。 | [Hooks Reference](https://geminicli.com/docs/hooks/reference/)（2026-12-09） |
| **DeepSeek Harness (`dsh`)** | 基于 Cordis“一切皆插件”时空可组合架构的开源 Agent Harness。 | [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)（2026） |
| **Cursor** | 超大 MCP 返回落盘为工作区文件并返回指针，被缩短的描述附带显式 `... [truncated]` 标记。 | [Cursor Forum](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)（2026-08-14） |
| **OpenCode** | 在 `.opencode/skills/<name>/SKILL.md` 发现技能，并指出压缩后需显式重注入活跃技能 ID 防止遗忘。 | [Post-Compaction Skills](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)（2026-10-17） |
| **Pi (`earendil-works/pi`)** | 极简可扩展编程 Agent Harness（`pi-agent-core` / `pi-ai` / `pi-coding-agent`），通过插件包按需扩展。 | [earendil-works/pi](https://github.com/earendil-works/pi)（2026） |
| **Hermes Agent** | 跨模型提供商的 Agent Harness，包含压缩看门狗、持久化状态与留出集置换检验自演化评估工具。 | [NousResearch/hermes-agent](https://github.com/nousresearch/hermes-agent)、[hermes-agent-self-evolution](https://github.com/nousresearch/hermes-agent-self-evolution)（2026-12） |

## 路线图

计划在 `v0.2.0` 中补充 `04_subagent_isolation`、`05_loop_breaker` 与 `06_permission_sandbox`，详见 [`ROADMAP.md`](ROADMAP.md)（当前版本不提供空壳占位实现）。

## 许可证

MIT © 2026 Evan A. Xiong
