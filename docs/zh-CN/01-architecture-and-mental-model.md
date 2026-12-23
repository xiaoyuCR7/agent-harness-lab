[English](../en/01-architecture-and-mental-model.md) | 简体中文

# 01 — 架构与心智模型

> **核心信条：** *智能来自模型，可靠性、成本与安全来自 Harness。*

> **本章你将学到：** 编程 Agent 的三层嵌套循环、确定性生命周期 Hook 的位置，以及 2026 年末主流 Harness 的架构差异。  
> **跳过本章的典型症状：** 把缓存抖动、静默截断或提示词级安全失效统统归咎于“模型不够聪明”。

## 核心问题与失效模式

在 *The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation*（[Vats & Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585)，2026-06-08）中，固定模型权重进行 **300 次受控实验**（3 套 Harness × 2 款模型 × 50 道 Terminal-Bench Pro 任务），结果显示**每解决一题消耗的 Token 相差 40 倍**，而同模型配对通过率差异仅在 **0–8 pp**。该论文还引用了 **Terminal-Bench 2.0**（Merrill 等，2026）：Claude Opus 4.5 在不同 Harness 下得分为 **52.1% vs. 57.8%（+5.7 pp）**，输入 Token 却相差 **65 倍（256.9M vs. 3.9M）**。

## 三层嵌套循环

```text
+-----------------------------------------------------------------------+
| Meta Loop（评估与运维循环）                                            |
|  - 离线回放基准、回归门禁、故障分类统计                                 |
|  +-----------------------------------------------------------------+  |
|  | Outer Loop（任务与会话编排循环）                                 |  |
|  |  - 子 Agent、Git Worktree、预算控制、检查点、上下文压缩          |  |
|  |  +-----------------------------------------------------------+  |  |
|  |  | Inner Loop（单轮执行循环）                                 |  |  |
|  |  |  Prompt -> 模型推理 -> 工具调用 -> 策略门禁 -> 结果回填    |  |  |
|  |  +-----------------------------------------------------------+  |  |
|  +-----------------------------------------------------------------+  |
+-----------------------------------------------------------------------+
```

- **Inner Loop（内循环）：** 单次模型推理、工具策略检查、执行与有界结果格式化。
- **Outer Loop（外循环）：** 跨轮次状态管理——压缩、子 Agent 委派、重试熔断、预算与 Git Worktree 隔离。
- **Meta Loop（元循环）：** 通过离线回放和线上遥测判断 Harness 改动究竟是变好还是退化。

## 生命周期事件与确定性执行点

2026 年末的主流 Harness 通过确定性生命周期 Hook 实施策略，而不是只靠提示词口头叮嘱。请注意**不同产品的 Hook 命名并不相同**：

| 阶段概念 | Claude Code | Gemini CLI（[文档](https://geminicli.com/docs/hooks/reference/)） | 核心用途 |
| :--- | :--- | :--- | :--- |
| 会话启动 | `SessionStart` | `SessionStart` | 加载冻结系统提示词、常驻工具与工作区根目录 |
| 工具执行前 | `PreToolUse` | `BeforeTool` | 校验路径、分类命令、检查预算（Gemini CLI 中退出码 `2` 阻断） |
| 工具执行后 | `PostToolUse` | `AfterTool` | 密钥脱敏、超大输出截断并落盘 |
| 上下文压缩前 | `PreCompact` | `PreCompress` *（仅通知）* | 快照约束、已修改文件与未解决报错（Gemini CLI 中无法阻断压缩） |
| 结束校验 | `Stop` | `AfterAgent` / `SessionEnd` | 退出前检查测试门禁与交接契约 |

> **文档说明：** Gemini CLI Hook 参考文档最后更新于 2026-12-09（免费版 / Google One 用户已于 2026-06-18 迁移至 Antigravity CLI）。

## 2026 年末主流 Harness 生态综合

- **Claude Code**（[提示词缓存](https://code.claude.com/docs/en/prompt-caching)、[Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)）：分层前缀缓存（`System prompt` → `Project context` → `Conversation`）。TTL 取决于计费桶：Claude 订阅额度内主对话为 **1h**；API Key / 云平台 / 超额额度与子 Agent 默认 **5m**。
- **OpenAI Codex CLI**（[`openai/codex#6426`](https://github.com/openai/codex/issues/6426)）：`AGENTS.md` 指令层、Shell 沙箱、**256 行或 10 KiB**（先到为准）首尾截断，保留前 128 + 后 128 行。
- **Gemini CLI**（[Hooks 参考](https://geminicli.com/docs/hooks/reference/)）：JSON stdin/stdout Hook 生命周期，退出码 `2` 阻断（`stderr` 作为拒绝原因），`PreCompress` 为异步只读通知。
- **DeepSeek Harness (`dsh`)**（[GitHub](https://github.com/deepseek-ai/deepseek-harness)）：开发者预览版（`v0.3.0-rc.x`），基于 TypeScript + **Cordis** 的“万物皆插件”架构。
- **Cursor**（[官方回复](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)，2026-08-14）：超大 MCP 响应保存到工作区文件并返回指针，过长描述添加 `... [truncated]` 标记。
- **OpenCode / 活跃技能账本**（[文章](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)，2026-10-17）：压缩后保留 `<active_skills>` 简短摘要头。
- **Pi**（[GitHub](https://github.com/earendil-works/pi)）：极简可扩展编程 Agent 框架，刻意不包含内置子 Agent、Plan 模式与权限系统（建议外部容器/微虚拟机隔离）。
- **NousResearch/hermes-agent**（[GitHub](https://github.com/nousresearch/hermes-agent)）：配套 `hermes-agent-self-evolution` 工具包，基于留出任务与回归测试演化技能与提示词。

## 亲手运行

```bash
python3 -m eval.runner --output-dir results && cat results/benchmark_table.md | head -n 16
```

**预期输出（节选）：**

```text
Wrote ablation reports to results
# Offline Deterministic Replay Benchmark
- **Version:** `0.2.0`
- **Mode:** `offline_deterministic_replay` (zero API calls, deterministic tokenizer)
```

## 2 分钟小实验

打开 [`results/benchmark_summary.json`](../../results/benchmark_summary.json)，找出哪两个原语消除了最多的 `prefix_invalidations`（`19 → 0` 和 `2 → 0`）；再找出哪个原语刻意允许某项指标上升（`final_tokens: 968 → 1149`）以换取可靠性。

## 何时不应过度设计 Harness

对于一次性脚本、单轮问答工具或只有 2 个固定工具的小工作流，引入子 Agent、`tool_search` 和多轮压缩只会增加调试成本。等实测出现上下文膨胀、缓存抖动或死循环后再逐项引入原语。

## 本章自检清单

- [ ] 将 **模型 + Harness** 作为评估最小单元，而不是只比较模型名字。
- [ ] 把确定性机制（超时、截断、权限）写进代码，而不是只写在系统提示词里。
- [ ] 从第一天起就隔离静态前缀层与动态轮次后缀。
- [ ] 记录结构化生命周期事件，保证每一轮都能离线回放。

---
**首页：** [README](../../README.zh-CN.md) | **下一章：** [02 — 工具设计与 Schema 加载 →](02-tool-design-and-schema-loading.md)
