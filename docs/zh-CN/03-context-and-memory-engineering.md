[English](../en/03-context-and-memory-engineering.md) | 简体中文

# 03 — 上下文与记忆工程

> **核心信条：** *大胆压缩散文细节，死守关键不变量，绝不静默截断。*

> **本章你将学到：** 四层编程 Agent 记忆架构（`AGENTS.md` / 草稿本 / 落盘日志 / 检查点）、锚点保留压缩如何实现 **100.0%** 规则/修改/报错/技能召回，以及落盘分页如何在保留尾部报错的前提下削减 **87.6%** 的日志上下文。  
> **跳过本章的典型症状：** 会话中后段遗忘早期禁令（如偷偷改动了 `migrations/0001_initial.sql`），以及静默截断砍掉 `FAILED` 汇总后模型自信胡说。

---

## 1. 四层记忆架构：上下文窗口 ≠ 记忆

很多团队把“上下文窗口”和“记忆”混为一谈。生产级编程 Agent 会按易变性、持久性和读取成本拆成四个清晰层级：

```text
Layer 1：工作上下文（Active KV-Cached Payload）
  - 系统提示词、常驻工具、<compaction_checkpoint>、最近 N 轮原始对话
  - 访问最快、每轮计费最贵，必须严格有界。

Layer 2：结构化压缩检查点（会话内持久状态）
  - 硬约束、已修改文件列表、未解决报错、active_skills
  - 经由 PreCompact 钩子提取，并在压缩后重水合置顶。

Layer 3：文件系统即记忆（Filesystem-as-Memory）
  - 仓库规则（AGENTS.md / CLAUDE.md）、进度文件 progress.md、
    落盘工具日志（spill_<hash>.log）按游标按需读取。
  - 容量近似无限、闲置 Token 成本为 0、可用 git 审查。

Layer 4：跨会话长期记忆（项目约定与技能账本）
  - 沉淀下来的架构规范、复盘经验、已验证技能。
  - 仅在人工确认或回归测试通过后才晋升写入。
```

### 全量预注入 vs. Grep/Ripgrep vs. 向量 RAG

| 检索方式 | 延迟 / 基建成本 | 精确符号与路径召回 | 典型失效模式 |
| :--- | :---: | :---: | :--- |
| **全量预注入** | 零 | 极高（前提是放得下） | 撑爆上下文、内容陈旧、击穿缓存 |
| **文件系统 `rg` / `glob`** | 极低、零数据库 | **精确** | 语义近义词易漏检 |
| **向量 RAG** | 需维护索引同步 | 对函数名/行号偏弱 | 编辑后切片过期、静默漏召回 |

对于百万行以内的代码库，**确定性文件检索（`rg`/`glob`）+ 精简分层 `AGENTS.md` + 落盘句柄**在准确性、时效性和运维成本上通常远胜向量 RAG。

---

## 2. 毁掉长会话的两类静默 Bug

1. **约束与报错失忆：** 滑动窗口直接丢弃早期用户规则（`MUST NOT add third-party runtime dependencies`）、改过的文件、未解决报错和活跃技能。注意 Naive 最终 Token 看似更短（`773` vs. `954`），唯一原因是它静默忘掉了 `90.0%` 的锚点！
2. **静默截断输出：** 直接灌入 60 KB `pytest`/构建日志会瞬间撑爆窗口；反之，静默 `output[:10_240]` 切片会无声砍掉末尾的 `FAILED` 汇总，模型却毫不知情。

```text
被驱逐轮次 ---> [PreCompact 钩子] ---> [extract_anchors()]
                                         |- constraints（硬约束）
                                         |- files_modified（已修改文件）
                                         |- open_errors（仅未解决报错！）
                                         |- active_skills（活跃技能）
                                               |
[冻结系统前缀] + [<compaction_checkpoint>] + [最近 N 轮原始对话]

超大工具输出（> 10 KiB 或 > 256 行）
  |-- 完整原文 ---> 磁盘文件：spill_<hash>.log
  |-- 有界预览 ---> [头部 20 行] ... [截断标记 + 句柄 + 游标] ... [尾部 25 行]
```

> **业界真实做法：** OpenAI Codex CLI 强制限制 **256 行或 10 KiB**（先到为准），保留前 128 + 后 128 行（[`openai/codex#6426`](https://github.com/openai/codex/issues/6426)）。Cursor 会把超大 MCP 返回写入工作区文件并返回指针，过长描述标为 `... [truncated]`（[官方论坛](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384)）。Active Skill Ledger 模式会在压缩后保留紧凑的 `<active_skills>` 摘要头（[文章](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html)）。

---

## 3. 代码逐行剖析：原语 01 — 上下文压缩

对比 [`primitives/01_context_compaction/naive.py`](../../primitives/01_context_compaction/naive.py) 与 [`hardened.py`](../../primitives/01_context_compaction/hardened.py)。

### 3.1 过滤已解决报错与多轮合并

很多朴素摘要器容易犯一个隐蔽错误：把*早就修好的报错*一直留在 `open_errors` 里，诱导模型反复重修。`extract_anchors()` 会显式扫描解决标记：

```python
for msg in all_messages:
    content = str(msg.get("content", ""))
    tags = msg.get("tags", [])
    if "error_resolved" in tags or _RESOLVED_RE.search(content):
        for err_id in msg.get("resolves", []):
            resolved_markers.add(str(err_id))
```

在 `fixtures/refactoring_session.json` 中，`m3` 抛出 `TypeError`，`m4` 带 `"resolves": ["m3"]`，`m5` 抛出未解决的 `AssertionError`。最终只有 `m5` 会被保留进 `open_errors`。

面对多轮连续压缩，`HardenedCompactor` 会把新提取的锚点合并进 `self._anchors`，防止第二轮压缩把第一轮的禁令磨掉：

```python
for field_name in ("constraints", "file_edits", "open_errors", "active_skills"):
    merged = getattr(self._anchors, field_name)
    for value in getattr(extracted, field_name):
        _dedupe_append(merged, value)
```

### 3.2 真实渲染的 `<compaction_checkpoint>` 样本

直接由 `HardenedCompactor` 在 `fixtures/refactoring_session.json` 上生成：

```xml
<compaction_checkpoint>
constraints:
  - Refactor the billing ledger module to support idempotency keys. CONSTRAINT: MUST NOT add any third-party runtime dependencies. CONSTRAINT: MUST preserve backwards compatibility for LedgerClient.post_entry(). CONSTRAINT: NEVER modify migrations/0001_initial.sql.
  - CONSTRAINT: Keep all audit log timestamps in UTC ISO-8601 format.
files_modified:
  - src/billing/ledger.py
  - src/billing/types.py
  - src/billing/service_9.py
  - src/billing/service_13.py
open_errors:
  - pytest run #2: AssertionError: duplicate key 'req-99' created 2 rows instead of 1 in tests/test_idempotency.py:88
active_skills:
  - safe-refactor
</compaction_checkpoint>
```

可以看到 `src/billing/store.py` 仍在尾部原始轮次（`keep_last_n=6`）里，而更早的 4 个已修改文件、两轮硬约束、未解决报错和 `safe-refactor` 技能都被稳定置顶。

---

## 4. 代码逐行剖析：原语 03 — 输出分页与落盘

对比 [`primitives/03_output_pagination/naive.py`](../../primitives/03_output_pagination/naive.py) 与 [`hardened.py`](../../primitives/03_output_pagination/hardened.py)。

### 4.1 内容寻址句柄与不透明游标

当 `raw_bytes > self.max_bytes`（`10_240`）或 `total_lines > self.max_lines`（`256`）时，`HardenedOutputHandler.handle()` 将原文原样落盘，并生成指向省略段首行的 URL-safe Base64 游标：

```python
digest = sha256_prefix(f"{label}:{output}", length=12)
handle_id = f"spill_{digest}"
spill_path = self.spill_dir / f"{handle_id}.log"
spill_path.write_text(output, encoding="utf-8")

head = lines[: self.head_lines]
tail = lines[-self.tail_lines :] if total_lines > self.head_lines else []
omitted = max(0, total_lines - len(head) - len(tail))
next_cursor = _encode_cursor(len(head)) if omitted > 0 else None
```

### 4.2 真实截断预览样本（`pytest_420_run`，433 行 / 27,897 字节）

```text
$ pytest -vv tests/
platform linux -- Python 3.11.2, pytest-8.3.0
rootdir: /workspace/billing-service
collected 420 items
... [此处省略展示第 5–20 行头部内容] ...
... [truncated: omitted 388 lines | total 433 lines, 27897 bytes | handle=spill_aef24ec6440d | next_cursor=MjA | hint: call read_page(handle_id, cursor) to inspect middle lines] ...
... [此处省略展示第 409–429 行尾部内容] ...
E   AssertionError: assert 2 == 1
=========================== short test summary info ============================
FAILED tests/test_idempotency.py::test_concurrent_post_entry - AssertionError
========================= 1 failed, 419 passed in 14.22s =======================
```

`MjA` 解码后正好是 `20`（紧接前 20 行头部之后）。调用 `read_page("spill_aef24ec6440d", cursor="MjA", limit_lines=60)` 即可无损遍历中段日志——在 `make bench` 中以 `7` 次分页读取成功找回 **2/2** 处埋在中段的 `ROOT_CAUSE_NEEDLE`。

---

## 5. Prompt Cache 卫生规范

- **保持 `AGENTS.md` / `CLAUDE.md` 静态：** 不要往 Zone 1 放时间戳、随机 ID 或实时 `git status`。
- **趁缓存温热时压缩：** 在 Claude Code 中，`/compact` 会替换对话历史（让 Zone 3 失效，但热缓存下摘要调用本身仍可命中前缀），而 `/rewind` 可回退至已缓存前缀（[提示词缓存文档](https://code.claude.com/docs/en/prompt-caching)）。
- **核对 Hook 语义：** Gemini CLI 的 `PreCompress` **仅作异步通知**，无法阻断/改写压缩或注入 `additionalContext`（[Hooks 文档](https://geminicli.com/docs/hooks/reference/)）。

---

## 6. 权衡汇总（`v0.3.0` 实测）

| 策略 | 锚点 / 尾部召回 | 上下文体积 | 代价与风险 |
| :--- | :---: | ---: | :--- |
| 滑动窗口截尾 | `10.0%` | `773` tok | 静默丢弃约束与未解决报错 |
| 锚点保留检查点 | **`100.0%`** | `954` tok（`+181`） | 需配合已解决报错过滤 |
| 无界原始 stdout（2 份日志） | `2/2` 尾部 | `22,279` tok | 过早触发压缩 |
| 静默 `10 KiB` 切片 | **`0/2`** 尾部 | 有界 | 无声砍掉末尾失败汇总 |
| 首尾预览 + 落盘 + 游标 | **`2/2` 尾 + `2/2` 中段** | **`2,765` tok（`-87.6%`）** | 读取中段需额外 `read_page` |

---

## 7. 亲手运行

```bash
python3 -c "from eval.runner import run_compaction_ablation as c, run_output_pagination_ablation as p; import json; print(json.dumps({'01': c()['hardened'], '03': p()['hardened']}, indent=2))"
```

**预期输出：**

```json
{
  "01": {
    "final_tokens": 954,
    "dropped_messages": 15,
    "constraint_recall": 1.0,
    "file_recall": 1.0,
    "error_recall": 1.0,
    "overall_anchor_recall": 1.0,
    "cache_prefix_reuse_ratio": 0.3391,
    "prefix_invalidations": 0,
    "pre_compact_hook_calls": 12,
    "active_skills_retained": [
      "safe-refactor"
    ]
  },
  "03": {
    "total_preview_bytes": 7115,
    "total_initial_tokens": 2765,
    "tail_errors_retained": 2,
    "spilled_artifacts": 2,
    "middle_needles_recovered": 2,
    "pagination_reads_to_locate": 7,
    "truncation_disclosed": true
  }
}
```

---

## 8. 2 分钟小实验（一行可跑）

向 `HardenedOutputHandler(max_lines=100, head_lines=10, tail_lines=10)` 传入 300 行日志，验证第 300 行仍在初始预览中，并通过 `read_page` 找回第 150 行：

```bash
python3 -c "import tempfile; from primitives import load_primitive; H=load_primitive('03_output_pagination','hardened').HardenedOutputHandler; log='\n'.join(f'line {i:03d}' for i in range(1,301)); td=tempfile.TemporaryDirectory(); h=H(spill_dir=td.name,max_bytes=4096,max_lines=100,head_lines=10,tail_lines=10); r=h.handle(log); p=h.read_page(r.handle_id,r.next_cursor,limit_lines=150); print('tail_ok:', 'line 300' in r.text, 'mid_ok:', 'line 150' in p.text, 'omitted:', r.omitted_lines, 'cursor:', r.next_cursor)"
```

<details>
<summary>查看预期输出与结论解读</summary>

```text
tail_ok: True mid_ok: True omitted: 280 cursor: MTA
```

Base64 的 `MTA` 解码就是 `"10"`，刚好指向第 11 行（索引 10）。初始上下文只放进 `20` 行（省略 `280` 行），但 `line 300` 立即可见且 `line 150` 随时可无损翻页找回。

</details>

---

## 9. 何时不应使用这些策略

- **低于预算 50% 时不要提前压缩：** 任何摘要或驱逐都会损失细微语境。
- **无状态单次 Webhook 中不要返回落盘句柄：** 没有后续 `read_page` 工具调用能力时，磁盘句柄只是无效文本。
- **别只靠正则抓复杂自然语言约束：** 应将结构化元数据标签（`files_modified`、`resolves`、`active_skills`）与检查点校验结合使用。

---

## 参考原语

- 上下文压缩：[`primitives/01_context_compaction/`](../../primitives/01_context_compaction/README.zh-CN.md)（`NaiveCompactor` vs. `HardenedCompactor`）
- 输出分页：[`primitives/03_output_pagination/`](../../primitives/03_output_pagination/README.zh-CN.md)（`NaiveOutputHandler` vs. `HardenedOutputHandler`）

## 本章自检清单

- [ ] 清晰区分工作上下文、压缩检查点、文件系统产物和跨会话长期记忆。
- [ ] 在写入 `open_errors` 前过滤已解决的旧报错。
- [ ] 压缩后重新水合 `active_skills`、已修改文件和硬约束。
- [ ] 严禁静默截断工具输出；务必返回 `truncated`、字节/行数、`handle_id` 与 `next_cursor`。
- [ ] 同时保留**头部**（命令上下文）与**尾部**（退出码 / 失败汇总）。

---
**上一章：** [← 02 — 工具设计与 Schema 加载](02-tool-design-and-schema-loading.md) | **下一章：** [04 — 子 Agent、异步与隔离 →](04-subagents-async-and-isolation.md)
