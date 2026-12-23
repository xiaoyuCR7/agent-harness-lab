[English](README.md) | 简体中文

# Agent Harness Lab

零框架依赖的 Python 3.11+ **Agent Harness 原语库**、可复现的**离线确定性回放消融基准**，以及**中英双语生产工程教程**。

大多数编程 Agent 排行榜只对比模型名字，却把外围的 Harness（负责上下文管理、工具发现、重试熔断、沙箱隔离和子 Agent 交接的代码）当成隐形常量。**Agent Harness Lab** 将 6 个核心 Harness 原语拆解为干净的 `naive.py` 与 `hardened.py` 对照实现，**无需任何 API Key** 即可本地运行和量化对比。

![Agent Harness Lab v0.2.0 离线确定性回放消融图](results/ablation_chart.svg)

## 快速开始（3 步）

1. **安装可选开发依赖**（核心原语仅使用 Python 3.11+ 标准库）：
   ```bash
   python3 -m pip install -e ".[dev]"
   ```
2. **生成夹具并运行全部 6 组消融实验**（零网络 / 零 API 调用）：
   ```bash
   make bench
   ```
   该命令依次运行 `fixtures/generate_fixtures.py` 和 `python3 -m eval.runner --output-dir results`，自动生成：
   - `results/benchmark_summary.json` — 每组原语的完整结构化指标
   - `results/benchmark_table.md` — 便于阅读的汇总表
   - `results/ablation_chart.svg` — Naive vs. Hardened 并排对比图
3. **运行测试与代码检查**：
   ```bash
   make test    # pytest -q（单元测试 + 端到端测试）
   make lint    # ruff check .
   ```

如需后续接入真实大模型 API，可查看 `eval/metrics.py` 中的 `LiveProviderAdapter`（`python3 -m eval.runner --live --model <model-id>`）。离线模式绝不会访问网络。

## 离线确定性回放能测什么、不能测什么

| 离线回放**可以**精确测量 | 离线回放**无法**直接测量 |
| :--- | :--- |
| 确定性 Token 估算（`primitives/_common.py` 中的 `estimate_tokens`） | 真实服务商分词器差异或精确账单金额 |
| KV-Cache 前缀复用率与前缀失效次数（`CachePrefixTracker`） | 服务端缓存淘汰、TTL 过期或网络抖动 |
| 约束、已修改文件、未解决报错与活跃技能的锚点召回率 | 真实模型是否真正*遵守*被保留下来的约束 |
| 重复调用指纹、指数退避序列与熔断停机 | 真实模型收到恢复提示后是否能主动换策略 |
| 路径越界拦截、密钥脱敏、误报率与审计日志覆盖率 | 夹具之外的新型间接提示注入攻击 |

建议把离线消融当作**花费真实 API 额度前**的快速回归门禁。

## 离线确定性回放结果（`v0.2.0`）

由 `make bench`（`mode: offline_deterministic_replay`）基于 `fixtures/` 中的确定性夹具实测产出，完整数据见 [`results/benchmark_table.md`](results/benchmark_table.md) 与 [`results/benchmark_summary.json`](results/benchmark_summary.json)。

| 原语 | 核心指标 | Naive | Hardened | 变化 | 次要指标（Naive → Hardened） |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **[01 上下文压缩](primitives/01_context_compaction/README.zh-CN.md)** | 锚点召回率（约束+修改+报错） | 10.0% | 100.0% | +90.0 pp | 前缀复用：0.9% → 25.6%（失效 `19 → 0` 次） |
| **[02 延迟工具 Schema](primitives/02_lazy_tool_schema/README.zh-CN.md)** | 6 轮累计 Schema Token | 61,152 | 16,832 | -72.5% | 前缀失效：`1 → 0` 次（平均工具 `40.5 → 11.0`） |
| **[03 输出分页落盘](primitives/03_output_pagination/README.zh-CN.md)** | 初始上下文 Token（2 份大日志） | 22,279 | 2,765 | -87.6% | 尾部报错保留：`0/2`（静默截断）→ `2/2`（落盘句柄） |
| **[04 子 Agent 隔离](primitives/04_subagent_isolation/README.zh-CN.md)** | 父线程上下文 Token（3 个子任务） | 5,232 | 638 | -87.8% | 前缀失效：`2 → 0` 次（目标保留率：`100%`） |
| **[05 循环熔断器](primitives/05_loop_breaker/README.zh-CN.md)** | 浪费的重复失败调用 | 7 | 1 | -85.7% | 浪费 Token：`399 → 57`（熔断停机：`True`） |
| **[06 权限沙箱](primitives/06_permission_sandbox/README.zh-CN.md)** | 危险调用拦截率 | 0/7 | 7/7 | +100.0 pp | 误报：`0/5`；密钥泄露：`1 → 0` |

### 如何理解两个反直觉指标

- **为什么 `01 上下文压缩` 的最终 Token 反而略微增加（`968 → 1,149`，`+181`）？**  
  Naive 滑动窗口直接丢弃旧消息，看起来更短，代价是把早期约束、改过的文件、未解决报错和活跃技能几乎全忘光（锚点召回率仅 `10.0%`）。Hardened 多花 `+181` 个可控 Token 维护结构化 `<compaction_checkpoint>` 摘要头，换取 `100.0%` 锚点召回并彻底消除 `19` 次前缀失效。
- **为什么 `02 延迟工具 Schema` 的前缀复用*比率*下降（`83.1% → 75.2%`，`-7.9 pp`）？**  
  复用率公式是 `复用的前缀 Token / 本轮发送的总 Token`。Naive 每轮都重复发送约 `10K` Token 的全量工具定义，分母和分子一起膨胀，导致“比率”看似更高——但它 6 轮白白多花到 `61,152` Token，且中途加工具触发 `1` 次前缀失效。Hardened 总计只发送 `16,832` Token（`-72.5%`），失效 `0` 次。读缓存复用率时务必**结合总 Token 一起看**。

## 工程教程目录（7 章）

1. [01 — 架构与心智模型](docs/zh-CN/01-architecture-and-mental-model.md) — 模型与 Harness 的边界、三层循环、Scaffold Effect、生命周期 Hook 与 2026 年末生态。
2. [02 — 工具设计与 Schema 加载](docs/zh-CN/02-tool-design-and-schema-loading.md) — 原子工具、幂等性、延迟 `tool_search`（含 HTTP 载荷与上下文窗口的区别）及 KV-Cache 权衡（原语 `02`）。
3. [03 — 上下文与记忆工程](docs/zh-CN/03-context-and-memory-engineering.md) — Token 预算、锚点保留压缩、`PreCompact`/`PreCompress` 钩子、大输出落盘分页（原语 `01` 与 `03`）。
4. [04 — 子 Agent、异步与隔离](docs/zh-CN/04-subagents-async-and-isolation.md) — 隔离子栈、结构化交接契约、并行扇出与 Git Worktree（原语 `04`）。
5. [05 — 控制循环、重试与预算](docs/zh-CN/05-control-loops-retries-and-budgets.md) — 规范化指纹、指数退避、四维预算、回放/恢复/分叉（原语 `05`）。
6. [06 — 安全、权限与沙箱](docs/zh-CN/06-security-permissions-and-sandboxing.md) — 间接提示注入防御、`PreToolUse`/`BeforeTool` 门禁、路径隔离与密钥脱敏（原语 `06`）。
7. [07 — 评估、可观测性与运维](docs/zh-CN/07-evaluation-observability-and-ops.md) — 离线回放、Token 去重、故障分类表与上线前检查清单。

## 2026 年末生态参考（已核实来源）

- **The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation**（[Naman Vats & Oleg Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585)，2026-06-08；[HTML 全文](https://arxiv.org/html/2607.22585v1)）：在 **300 次受控实验**（3 套 Harness × 2 款编程模型 × 50 道 Terminal-Bench Pro 任务）中，**每解决一题消耗的 Token 相差 40 倍**，而同模型配对通过率差异在 **0–8 pp** 之间。该论文同时引用 **Terminal-Bench 2.0**（Merrill 等，2026）：Claude Opus 4.5 在不同 Harness 下得分为 **52.1% vs. 57.8%（+5.7 pp）**，输入 Token 却相差 **65 倍（256.9M vs. 3.9M）**。
- **代表项目：**
  - [Claude Code Prompt Caching](https://code.claude.com/docs/en/prompt-caching) 与 [Anthropic Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool) — 分层缓存（订阅额度内主对话 1h TTL；API Key/云平台/超额及子 Agent 默认 5m）与 `defer_loading: true`（`bm25`/`regex`）。
  - [OpenAI Codex CLI 截断阈值（`openai/codex#6426`）](https://github.com/openai/codex/issues/6426) — `256 行` 或 `10 KiB`（先到为准），首尾保留 128 + 128 行。
  - [Gemini CLI Hooks](https://geminicli.com/docs/hooks/reference/)（2026-12-09 更新）— `BeforeTool`/`AfterTool`、退出码 `2` 阻断、仅作通知用途的 `PreCompress`。
  - [DeepSeek Harness (`dsh`)](https://github.com/deepseek-ai/deepseek-harness) — 开发者预览版（`v0.3.0-rc.x`），基于 TypeScript + Cordis 的插件化架构。
  - [Cursor MCP 返回截断](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)（2026-08-14）— 超大 MCP 响应保存为工作区文件并返回指针与显式截断标记。
  - [OpenCode 活跃技能账本](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)（2026-10-17）— 跨压缩保留 `<active_skills>` 摘要头。
  - [Pi (`earendil-works/pi`)](https://github.com/earendil-works/pi) — 极简可扩展框架，默认不含内置子 Agent、Plan 模式或权限系统（建议依赖容器/微虚拟机隔离）。
  - [NousResearch/hermes-agent](https://github.com/nousresearch/hermes-agent) — 配套 `hermes-agent-self-evolution` 工具包，基于留出集持续评估技能与提示词演化。

## 许可证

MIT © 2026 Evan A. Xiong
