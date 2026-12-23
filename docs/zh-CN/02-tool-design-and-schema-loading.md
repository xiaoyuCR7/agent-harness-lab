[English](../en/02-tool-design-and-schema-loading.md) | 简体中文

# 02 — 工具设计与 Schema 加载

> **核心信条：** *前缀保持小而冻结；低频工具按需再加载。*

> **本章你将学到：** 编程 Agent 的核心工具设计权衡（`edit_file` 方案对比、Bash vs 专用工具、自纠错报错格式）、延迟 `tool_search` 如何在 **0** 前缀失效下把 Schema Token 削减 **72.5%**，以及为何不能单独盯着“缓存命中率”看。  
> **跳过本章的典型症状：** 每轮对话都为 ~10,000 个没用到的 MCP Schema 付费，脆弱的行号 patch 反复改坏文件，中途接入一个 MCP Server 就击穿整段提示词缓存。

---

## 1. 编程 Agent 工具设计的核心工程权衡

Schema 加载决定*有多少工具定义*进入上下文；工具设计决定模型能否**一次用对**。在优化 Token 之前，先把三个接口决策做正确。

### 1.1 文件编辑：为什么行号 Patch 输给了 Search-and-Replace

编程 Agent 调用频率最高的写工具就是修改已有文件，业界主要有四种设计：

| 编辑策略 | Token 开销 | 典型失效模式 | 最适用场景 |
| :--- | :---: | :--- | :--- |
| **整文件重写** | 极高 | 大文件易截断、首字延迟高、容易误删无关代码 | 新建文件或 `< 120` 行小文件 |
| **行号区间 Patch** | 低 | 前序编辑导致行号偏移，极易 off-by-one | 仅适合刚精确读完行号的场景 |
| **唯一 Search-and-Replace** | 低–中 | `old_string` 不唯一时直接安全报错 | 日常精准重构默认首选 |
| **Unified Diff（`apply_patch`）** | 低 | 模型偶发猜错上下文锚行 | 单文件多处跨段修改 |

**核心原则：** 匹配有歧义（`0` 处或 `> 1` 处）时务必**大声失败**。静默“替换第一处”会埋下极隐蔽的 Bug，后续排错成本远高于多一次重试。

### 1.2 Bash 与专用工具的边界

单个 `shell(command)` 虽然万能，但把最高频的 5–8 个动作封装成带类型的专用工具（`fs_read_file`、`edit_file`、`grep_text`、`git_diff`、`run_pytest`）有三大结构性优势：

1. **策略门禁更清晰：** 校验 `fs_read_file(path="src/app.py")` 简单无歧义；校验任意 Bash 字符串则需要 `shlex` 解析、元字符拦截和 OS 沙箱（见第 [06 章](06-security-permissions-and-sandboxing.md)）。
2. **默认有界返回：** 专用读写/搜索工具天然返回行号区间和分页游标，而不是动辄 40 KB 原始日志。
3. **可观测与联动更精准：** 日志能一眼区分 `file_edit`（需重置 `LoopBreaker` 失败计数）和只读探测。

把 `shell` 留作灵活逃生口，而不是所有日常编辑的唯一入口。

### 1.3 结构化、可自纠错的报错契约

模型面对可操作报错能迅速换策略，面对干瘪的状态码只会原地瞎猜：

```json
// 反例：逼着模型盲猜发生了什么
{"error": "413 Payload Too Large"}

// 正例：写明原因、精确数量与下一步可执行调用
{
  "error": "output_truncated",
  "omitted_lines": 388,
  "handle_id": "spill_aef24ec6440d",
  "next_cursor": "MjA",
  "recovery_hint": "Call read_page(handle_id, cursor) or narrow grep scope."
}
```

此外，写入型外部工具（创建 PR、记账、触发部署）应显式支持**幂等键（idempotency key）**，确保瞬时超时重试不会制造重复副作用。

---

## 2. Schema 膨胀问题与延迟按需发现

当 Agent 接入 30–60 个 MCP 工具（Git、文件系统、测试、Lint、数据库、Docker、可观测性、文档）时，全量热加载每轮都会把整个 JSON 目录塞进 Zone 2：

```text
Naive（全量热加载 — 41 个工具 = 每轮 ~10.2K Token）：
  [System Prompt] [Tool 1 .. Tool 40 .. Tool 41*] [User Query]
                                   ^ 动态注册 MCP 工具直接击穿前缀！

Hardened（冻结前缀 + 延迟按需发现 + 追加式加载）：
  [System Prompt] [tool_search + fs_read_file] | [tool_ref: git_diff ...] [User Query]
  <------------- 冻结的静态前缀 --------------> | <---------- 动态后缀 -------------->
```

### 关键 API 细节：`defer_loading: true` 的真实边界

在 [Anthropic Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)（`tool_search_tool_regex_20251119` 与 `tool_search_tool_bm25_20251119`）中：

- `defer_loading: true` 控制的是**是否进入模型上下文窗口**，而*不是*从 HTTP 请求体中剔除。调用方仍需在 `tools` 数组中传入工具定义。
- 规模与默认参数：上限 **10,000** 个延迟工具；默认检索 `limit` 为 `5`；建议保留 **3–5** 个高频工具常驻非延迟；至少保留 **1** 个非延迟工具；标记 `defer_loading: true` 的工具不能附加 `cache_control`。
- OpenAI Responses API 在 GPT-5.4+ 上同样提供带 `defer_loading: true` 的 `tool_search`（[Scalekit, 2026-10-29](https://www.scalekit.com/blog/tool-search-ai-agents)）。
- 在 Claude Code 中，延迟模式下保持首轮工具列表不动，能确保会话中途 MCP Server 断连或新增工具不会击穿缓存前缀（[提示词缓存文档](https://code.claude.com/docs/en/prompt-caching)）。

---

## 3. 代码逐行剖析：`naive.py` vs. `hardened.py`

对比 [`primitives/02_lazy_tool_schema/naive.py`](../../primitives/02_lazy_tool_schema/naive.py) 与 [`hardened.py`](../../primitives/02_lazy_tool_schema/hardened.py)。

### 3.1 为什么注册顺序与未排序键会击穿缓存

```python
# naive.py：按注册顺序直接改写前缀列表
def register_dynamic_tool(self, tool: dict[str, Any]) -> None:
    self._tools.append(tool)

def build_turn_payload(self, user_query: str) -> NaiveToolTurn:
    tools_json = json.dumps(self._tools, separators=(",", ":"), ensure_ascii=True)
    return NaiveToolTurn(static_tools_json=tools_json, ...)
```

第 4 轮动态注册 `sec_scan_secrets`（`fixtures/tool_catalog_40.json`）后，`static_tools_json` 字节改变，直接触发缓存失效。

### 3.2 冻结前缀 + BM25 索引 + 追加式发现

```python
# hardened.py：在 __post_init__ 阶段一次性冻结 tool_search + 常驻核心工具
pinned = [TOOL_SEARCH_SCHEMA]
for name in sorted(self.pinned_names):
    if name in self._catalog:
        pinned.append(self._catalog[name])
self._frozen_prefix_json = json_dumps_canonical(pinned)


# 会话中途新增工具只更新本地检索索引，绝不改动冻结前缀！
def register_dynamic_tool(self, tool: dict[str, Any]) -> None:
    self._index_tool(tool)
```

在 `build_turn_payload(...)` 中，新检索到的工具定义按确定性发现顺序追加进 `dynamic_context`：

```python
append_blocks = [
    {"tool_reference": name, "schema": self._catalog[name]} for name in self._discovered_order
]
append_json = json_dumps_canonical(append_blocks) if append_blocks else ""
dynamic_context = f"{append_json}\n{user_query}" if append_json else user_query
```

### 3.3 真实序列化输出样本（第 1 轮）

在 `fixtures/tool_catalog_40.json`（`default_limit=3`、`pinned_names={"fs_read_file"}`）上实测得到：

- **冻结前缀（`static_tools_json`）：** 仅 `909` 字符（含 `tool_search` 与 `fs_read_file`，键已规范化排序）：
```json
[{"description":"Search deferred tools by natural-language query (BM25) or regex pattern.","input_schema":{"properties":{"limit":{"default":5,"type":"integer"},"mode":{"enum":["bm25","regex"],"type":"string"},"query":{"type":"string"}},"required":["query"],"type":"object"},"name":"tool_search"}, ...]
```
- **第 1 轮发现工具：** `['git_diff', 'git_status', 'git_blame']`（累计加载 `5` 个，对比 Naive `40` 个）
- **追加动态块（`dynamic_context` 节选）：**
```json
[{"schema":{"description":"Execute git operation 'diff' against the local workspace or configured service with structured JSON output.", ...},"tool_reference":"git_diff"}, ...]
```

单轮 Schema Token 直接从 **10,117** 降至 **1,187**。

---

## 4. 算笔明白账：为什么省了 72.5% Token，缓存复用*比率*反而变低？

这是评估延迟加载时最容易误读的指标陷阱：

| 指标（6 轮累计，`fixtures/tool_catalog_40.json`） | Naive（全量） | Hardened（延迟） | 变化 |
| :--- | ---: | ---: | ---: |
| 累计 Schema Token | **61,152** | **16,832** | **-72.5%** |
| 平均加载工具数 / 轮 | `40.5` | `11.0` | `-29.5` |
| 最大加载工具数 | `41` | `16` | `-25` |
| 中途新增工具是否可发现 | 是（全量常驻） | **是**（`sec_scan_secrets`） | — |
| 前缀失效次数 | `1` | **`0`** | `-1` |
| 缓存前缀复用率 | `83.1%` | `75.2%` | `-7.9 pp` |

原因很简单：

```text
prefix_reuse_ratio = 复用的前缀 Token / 本轮发送的总 Token

Naive：    第 1–6 轮每轮硬发 ~10,100 静态 Token -> 分子和分母同时虚胖
Hardened： 第 1 轮仅 ~1,187 Token，随按需发现缓增至 ~4,200
           -> 分母小得多，因此第 2–5 轮新增工具在比例上看似占比更高
           -> 但总发送量实实在在少掉了 44,320 Token（-72.5%）！
```

**铁律：** 永远不要孤立地优化缓存命中率。务必把 `cached_prefix_tokens`、`uncached_new_tokens` 和 `total_tokens_sent` 并排查看。

---

## 5. 亲手运行

```bash
python3 -c "from eval.runner import run_lazy_tool_schema_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**预期输出（节选）：**

```json
{
  "catalog_size": 41,
  "turns": 6,
  "naive": {
    "cumulative_schema_tokens": 61152,
    "avg_loaded_tools": 40.5,
    "max_loaded_tools": 41,
    "cache_prefix_reuse_ratio": 0.8313,
    "prefix_invalidations": 1
  },
  "hardened": {
    "cumulative_schema_tokens": 16832,
    "avg_loaded_tools": 11.0,
    "max_loaded_tools": 16,
    "dynamic_tool_discovered": true,
    "cache_prefix_reuse_ratio": 0.7523,
    "prefix_invalidations": 0
  }
}
```

---

## 6. 2 分钟小实验（一行可跑）

对比默认的 `mode="bm25"`（`eval/runner.py` 传入 `default_limit=3`，类默认 `4`）与精确的 `mode="regex"`（`limit=2`）：

```bash
python3 -c "import json; from fixtures.generate_fixtures import ensure_fixtures; from primitives import load_primitive; ensure_fixtures(); cat=json.load(open('fixtures/tool_catalog_40.json'))['tools']; R=load_primitive('02_lazy_tool_schema','hardened').HardenedToolRegistry; a=R(cat,{'fs_read_file'},default_limit=3).build_turn_payload('check db',search_query='db inspect schema',mode='bm25'); b=R(cat,{'fs_read_file'},default_limit=2).build_turn_payload('check db',search_query=r'^db_',mode='regex',limit=2); print('bm25(3):', a.schema_tokens, a.discovered_this_turn); print('regex(2):', b.schema_tokens, b.discovered_this_turn)"
```

<details>
<summary>查看预期输出与结论解读</summary>

```text
bm25(3): 1223 ['db_inspect_schema', 'db_explain_query', 'db_list_tables']
regex(2): 945 ['db_explain_query', 'db_inspect_schema']
```

从 `bm25(limit=3)` 切换到 `regex(limit=2)` 后，单轮 `schema_tokens` 从 `1,223` 降到 `945`（`-22.7%`）。同时注意 `regex` 按字典序截断，而 `bm25` 按相关性排序（把 `db_inspect_schema` 排第一）——这也是生产级 Harness 会同时提供两种模式的原因。

</details>

---

## 7. 何时不应使用延迟发现

- **小工具库（`<= 8–10` 个精简工具）**且几乎每轮都会用到：热加载省去一次额外发现轮次，延迟更低。
- **对单轮延迟极度敏感的路由场景**：多一轮 `tool_search` 调用可能让首字耗时翻倍。
- **工具描述写得含糊不清**：BM25 效果上限取决于工具名、描述与参数说明的质量；先写好描述再优化检索。

---

## 参考原语

- 可运行对比：[`primitives/02_lazy_tool_schema/`](../../primitives/02_lazy_tool_schema/README.zh-CN.md)（`NaiveToolRegistry` vs. `HardenedToolRegistry`）。

## 本章自检清单

- [ ] 编辑文件优先用唯一 Search-and-Replace 或 `apply_patch`，避免脆弱行号修改。
- [ ] 工具报错返回结构化恢复提示，写入型工具支持幂等键。
- [ ] 序列化前确定性排序工具 JSON 键（`sort_keys=True`）。
- [ ] Zone 2 只常驻 `tool_search` 和 3–5 个最高频核心工具。
- [ ] 同时支持自然语言（`bm25`）与正则（`regex`）检索，并限制 `limit`。
- [ ] 评估时始终把 `cache_prefix_reuse_ratio` 与 `cumulative_schema_tokens` 并排阅读。

---
**上一章：** [← 01 — 架构与心智模型](01-architecture-and-mental-model.md) | **下一章：** [03 — 上下文与记忆工程 →](03-context-and-memory-engineering.md)
