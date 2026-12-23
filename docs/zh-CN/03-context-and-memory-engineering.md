[English](../en/03-context-and-memory-engineering.md) | 简体中文

# 03 — 上下文与记忆工程

## 核心问题与失效模式

两类静默 Bug 最容易毁掉长编程会话：
1. **约束与报错失忆：** 滑动窗口压缩会丢弃早期用户规则（如“禁止新增依赖”）、已修改文件路径、未解决报错与活跃技能。
2. **静默截断输出：** 直接塞入 60 KB 构建日志会撑爆上下文；反之，用 `str(out)[:10240]` 静默切片会把末尾的 `FAILED` 汇总直接砍掉，且不给模型任何警告。

## 架构：锚点保留压缩 + 大输出落盘分页

```text
被驱逐的历史轮次 ---> [PreCompact 钩子] ---> [提取结构化锚点]
                                              |- constraints（硬约束）
                                              |- files_modified（已修改文件）
                                              |- open_errors（仅未解决报错）
                                              |- active_skills（活跃技能）
                                                    |
[冻结系统前缀] + [<compaction_checkpoint>] + [最近 N 轮原始对话]

超大工具输出（> 10 KiB 或 > 256 行）
  |-- 完整原文 ---> 磁盘文件: spill_<hash>.log
  |-- 有界预览 ---> [头部 20 行] ... [截断标记 + 句柄 + 游标] ... [尾部 25 行]
```

> **业界真实做法参考：** OpenAI Codex CLI 强制限制 **256 行或 10 KiB**（先到为准），保留前 128 行 + 后 128 行（[`openai/codex#6426`](https://github.com/openai/codex/issues/6426)）。Cursor 会把超大 MCP 返回写入工作区文件并返回指针，对过长描述加上 `... [truncated]`（[官方论坛](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)）。Active Skill Ledger 模式会在每次压缩后保留简短 `<active_skills>` 摘要头（[文章](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)）。

## Prompt Cache 卫生规范

- 不要在 `CLAUDE.md` / `AGENTS.md` / 系统提示词中嵌入时间戳、随机 ID 或实时 Git 分支名。
- 将易变的轮次元数据（`request_id`、当前时间）追加到动态后缀。
- 尽量在子任务间隙、缓存尚热时触发压缩：在 Claude Code 中，`/compact` 会替换历史（让对话层缓存失效，但热缓存下摘要请求本身仍可命中前缀），而 `/rewind` 会回退到已缓存的前缀（[提示词缓存文档](https://code.claude.com/docs/en/prompt-caching)）。
- 注意不同产品 Hook 语义差异：Gemini CLI 的 `PreCompress` **仅作异步通知**（无法阻断/改写压缩或注入 `additionalContext`，见 [Hooks 文档](https://geminicli.com/docs/hooks/reference/)）。

## 权衡对比

| 策略 | 早期规则召回 | 上下文体积 | 风险 |
| :--- | :--- | :--- | :--- |
| 仅滑动窗口截尾 | 低（本仓基准 `10.0%`） | 最小（`968` tok） | 静默违背早期约束 |
| 锚点保留检查点 | 高（本仓基准 `100.0%`） | 略增（`1,149` tok，`+181`） | 需过滤已解决的旧报错 |
| 原始 stdout 全量回填 | 完整可见 | 极大（`22,279` tok） | 提前触发压缩 |
| 首尾预览 + 落盘 + 游标 | 通过 `read_page` 完整可读 | 有界（`2,765` tok，`-87.6%`） | 读取中段需多 1 次调用 |

## 何时不应使用

- **短会话（低于上下文预算 50%）**不要激进压缩：每次压缩都可能损失细微语境。
- 如果运行环境**没有持久化磁盘或无法再次调用 `read_page`**（如无状态单次 Webhook），不要返回无效的落盘句柄，而应返回带明确截断标记的摘要。

## 参考原语

- 上下文压缩：[`primitives/01_context_compaction/`](../../primitives/01_context_compaction/README.zh-CN.md)（`NaiveCompactor` vs. `HardenedCompactor`）
- 输出分页：[`primitives/03_output_pagination/`](../../primitives/03_output_pagination/README.zh-CN.md)（`NaiveOutputHandler` vs. `HardenedOutputHandler`）

## 工程检查清单

- [ ] 驱逐历史前触发 `PreCompact` 钩子以持久化原始状态。
- [ ] 每次压缩后重新水合活跃技能 ID 与未解决报错。
- [ ] 严禁静默截断工具输出；务必返回 `truncated`、字节/行数、句柄 ID 和游标。
- [ ] 同时保留头部（调用上下文）与尾部（退出码 / 失败汇总）。

---
**上一章：** [← 02 — 工具设计与 Schema 加载](02-tool-design-and-schema-loading.md) | **下一章：** [04 — 子 Agent、异步与隔离 →](04-subagents-async-and-isolation.md)
