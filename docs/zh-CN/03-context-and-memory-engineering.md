[English](../en/03-context-and-memory-engineering.md) | 简体中文

# 03 — 上下文与记忆工程

## 核心问题与失效模式

长轮次编程会话中最常见的两个静默故障：
1. **约束与报错失忆：** 滑动窗口直接丢弃早期轮次，导致初始硬约束、已修改文件与未解决报错消失。
2. **静默输出截断：** 原样倾泻 60 KB 编译日志会撑爆上下文；反之，`str(out)[:10240]` 的静默切片会吞掉结尾的 `FAILED` 摘要且不提醒模型。

## 架构：锚点保留压缩 + 大输出落盘分页

```text
被驱逐轮次 ---> [PreCompact Hook] ---> [提取结构化锚点]
                                         |- constraints
                                         |- files_modified
                                         |- open_errors（仅未解决）
                                         |- active_skills
                                               |
[冻结系统前缀] + [<compaction_checkpoint>] + [最近 N 轮原始对话]

超大工具输出（> 10 KiB 或 > 256 行）
  |-- 完整原文 ---> 磁盘文件: spill_<hash>.log
  |-- 有界预览 ---> [头部 20 行] ... [截断提示 + 句柄 + 游标] ... [尾部 25 行]
```

## Prompt Cache 卫生规范

- `CLAUDE.md` / `AGENTS.md` / 系统提示词中禁止写入时间戳、随机 ID 与易变的分支行。
- 将 `request_id`、当前时间等易变元数据追加到动态尾部。
- 尽量在子任务边界趁缓存尚热时执行压缩，避免编辑中途触发自动压缩。

## 权衡对比

| 策略 | 早期规则召回率 | 上下文体积 | 主要风险 |
| :--- | :--- | :--- | :--- |
| 纯滑动窗口截断 | 低 | 最小 | 静默违反用户硬约束 |
| 锚点保留检查点 | 高 | 略增（约 +100–250 Token） | 需准确过滤已解决报错 |
| 原始无界 stdout | 完整可见 | 极大 | 瞬间耗尽预算触发频繁压缩 |
| 首尾预览 + 落盘 + 游标 | 完整可回读 | 有界（约 3–4 KB） | 查中间行需额外分页读取 |

## 参考原语

- 上下文压缩：[`primitives/01_context_compaction/`](../../primitives/01_context_compaction/)
- 输出分页：[`primitives/03_output_pagination/`](../../primitives/03_output_pagination/)

## 工程检查清单

- [ ] 驱逐历史前触发 `PreCompact` Hook 进行外部状态快照。
- [ ] 每次压缩后显式重注入活跃技能 ID 与未解决报错。
- [ ] 绝不静默截断输出；必须返回 `truncated`、字节/行数、句柄与游标。
- [ ] 同时保留头部（命令上下文）与尾部（退出码 / 失败摘要）。

---
**上一章：** [← 02 — 工具设计与 Schema 加载](02-tool-design-and-schema-loading.md) | **下一章：** [04 — 子 Agent、异步与隔离 →](04-subagents-async-and-isolation.md)
