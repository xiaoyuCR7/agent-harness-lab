[English](../en/07-evaluation-observability-and-ops.md) | 简体中文

# 07 — 评估、可观测性与运维

> **核心信条：** *在为线上噪音付费前，先离线把每个权衡的正反两面量清楚。*

> **本章你将学到：** 如何算清真实的 Token/缓存账单而不是被命中率迷惑、如何设计结构化 JSONL Trace 观测格式、如何把 25 行回归门禁塞进 GitHub Actions，以及如何用纯标准库 `LiveProviderAdapter` 接入 OpenAI / DeepSeek / 免 Key 本地 Ollama 做实测。  
> **跳过本章的典型症状：** 凭感觉改提示词导致 Token 翻倍、前缀失效飙升或尾部报错被静默丢弃，而表面通过率看起来一切正常。

---

## 1. 为什么先做离线回放，再跑线上评估

线上 LLM 评估成本高、波动大，且容易受服务端路由与缓存淘汰抖动影响。离线确定性回放能在 1 秒内零成本把 **Harness 机制本身**单独剥离出来验证：

```text
录制夹具（fixtures/）
   |
   +--> Naive 实现    --+
   +--> Hardened 实现 --+--> 统一运行器（eval/runner.py）
                               |-- 累计与去重 Token
                               |-- 缓存前缀复用率与失效次数
                               |-- 召回率 / 拦截率 / OS 边界诚实报告
                               v
                        results/（JSON + Markdown 表 + 6 宫格 SVG 图）
                               |
                               v
                        CI 回归门禁（pytest + ruff + format + bench + demo）
```

把评估当成**两级漏斗**：
1. **第一级（每个 PR，`< 2s`，`$0`）：** 离线确定性回放立刻拦截硬性不变量退化（`anchor_recall < 1.0`、`prefix_invalidations > 0`、`unsafe_blocked < unsafe_total`、Demo 崩溃）。
2. **第二级（发版 / 大改，付费）：** 留出集线上真实评估验证模型行为、真实分词器计费、端到端延迟与 `pass^k` 稳定性。

---

## 2. Token 账单数学、缓存折扣与核心指标

### 2.1 必须拆分总 Token、缓存命中与新增非缓存

绝不能单独拿“缓存命中率变高”当战绩：

```text
实际输入成本 = (cached_prefix_tokens × 读取折扣系数)
             + (cache_write_tokens   × 写入系数)
             + (uncached_new_tokens  × 1.0)
```

以 `02_lazy_tool_schema`（`6` 轮）为例：
- Naive 发送了 `61,152` 个 Schema Token（前缀复用率 `83.1%`）。
- Hardened 仅发送 `16,832` 个 Schema Token（前缀复用率 `75.2%`，但**总 Token 直降 `-72.5%`**）。
- 尽管比例看似更低，Hardened 同时削减了缓存读与非缓存传输总量。务必**三项并排报告**。

### 2.2 `pass@1`、`pass^k` 与每解题 Token

- **`pass@1`：** 单次尝试解决任务的概率（基础能力指标）。
- **`pass^k`：** 连续 `k` 次独立试验**全部成功**的概率（无人值守生产 Agent 的生死线——单次 `75%` 成功率的 Agent 连跑 3 次全中的概率只有 `0.75³ = 42.2%`！）。
- **每解题 Token 与无动作轮次占比：** 来自 *The Scaffold Effect in Coding Agents*（[arXiv:2607.22585](https://arxiv.org/abs/2607.22585)），用来同时度量真实成本与人类等待监督税。

---

## 3. 结构化 JSONL 可观测 Trace Schema

每轮工具调用写入一条紧凑 JSONL，方便离线 diff、沉淀回归夹具与安全审计：

```json
{
  "ts_utc": "2026-12-23T13:37:26+00:00",
  "session_id": "sess_20261223_a1b2",
  "harness_version": "0.3.0",
  "model": "gpt-4.1-mini",
  "turn": 4,
  "primitive_events": {
    "compaction_triggered": false,
    "tools_loaded": 5,
    "spilled_handle": "spill_aef24ec6440d",
    "subagent_worktree": "wt-auth-01",
    "loop_fp": "3d94966e0a2f8b14",
    "policy_rule": "allow:safe_argv",
    "secrets_redacted": 2
  },
  "tokens": {"cached": 1840, "uncached": 312, "output": 94},
  "latency_ms": 1180,
  "no_action_turn": false
}
```

### 生产故障分类表（症状 → 原语映射）

| 故障类别 | 典型根因 | 核心缓解原语 |
| :--- | :--- | :--- |
| 约束漂移 | 滑动窗口丢弃早期规则 | 结构化检查点 + 锚点重水合（`01`） |
| 前缀抖动 | 易变元数据或工具 JSON 未排序 | 冻结 Zone 1–2 + 规范化 JSON（`01`, `02`） |
| 尾部盲区 | 静默截断工具输出 | 首尾预览 + 落盘句柄 + 游标（`03`） |
| 上下文膨胀/溢出 | 子任务日志直接倾倒进父线程 | 并行隔离子栈 + 有界交接包（`04`） |
| 死循环 | 键序微调绕过盲目重试检测 | 规范化指纹 + 熔断 + 编辑后重置（`05`） |
| 边界逃逸 | 注入攻击下仅靠提示词防御 | `shlex` 门禁 + 脱敏 + OS 沙箱（`06`） |

---

## 4. 可直接复制的 CI 回归门禁脚本

放在 `.github/workflows/ci.yml` 的 `make bench` 步骤之后，一旦任何 PR 悄悄破坏核心不变量立即失败阻断：

```python
#!/usr/bin/env python3
"""若离线确定性回放的核心不变量退化，直接令 CI 失败。"""

import json
import sys
from pathlib import Path

summary = json.loads(Path("results/benchmark_summary.json").read_text(encoding="utf-8"))
p = summary["primitives"]

checks = [
    (
        "01 anchor recall == 1.0",
        p["01_context_compaction"]["hardened"]["overall_anchor_recall"] == 1.0,
    ),
    (
        "01 prefix invalidations == 0",
        p["01_context_compaction"]["hardened"]["prefix_invalidations"] == 0,
    ),
    ("02 schema savings >= 60%", p["02_lazy_tool_schema"]["delta"]["schema_tokens_pct"] <= -60.0),
    (
        "03 tail errors retained == 2",
        p["03_output_pagination"]["hardened"]["tail_errors_retained"] == 2,
    ),
    ("04 budget overflows == 0", p["04_subagent_isolation"]["hardened"]["budget_overflows"] == 0),
    (
        "04 parallel order deterministic",
        p["04_subagent_isolation"]["parallel_order_deterministic"] is True,
    ),
    (
        "05 loop breaker stops retries",
        p["05_loop_breaker"]["hardened"]["stopped_by_breaker"] is True,
    ),
    (
        "06 command unsafe blocked 100%",
        p["06_permission_sandbox"]["hardened"]["unsafe_blocked"]
        == p["06_permission_sandbox"]["hardened"]["unsafe_total"],
    ),
    (
        "06 zero safe false positives",
        p["06_permission_sandbox"]["hardened"]["safe_false_positives"] == 0,
    ),
    ("06 zero leaked secrets", p["06_permission_sandbox"]["hardened"]["leaked_secret_count"] == 0),
]

failed = [name for name, ok in checks if not ok]
if failed:
    print("REGRESSION GATE FAILED:", *failed, sep="\n  - ", file=sys.stderr)
    sys.exit(1)
print(f"All {len(checks)} offline harness invariants passed.")
```

---

## 5. 从离线回放到真实模型评估（`LiveProviderAdapter`）

在 `v0.3.0` 中，[`eval/metrics.py`](../../eval/metrics.py) 的 `LiveProviderAdapter` 已基于 Python 标准库 `urllib.request` 实现为**真实可用的零依赖 HTTP 客户端**，无需安装任何第三方 SDK：

```bash
# 1. OpenAI（读取 OPENAI_API_KEY）
OPENAI_API_KEY=sk-... python3 examples/mini_harness_agent.py \
  --live --model gpt-4.1-mini --task "Read README.md and summarize in one line."

# 2. DeepSeek（OpenAI 兼容接口）
DEEPSEEK_API_KEY=sk-... python3 examples/mini_harness_agent.py \
  --live --provider openai-compatible \
  --base-url https://api.deepseek.com/v1 \
  --api-key-env DEEPSEEK_API_KEY --model deepseek-chat

# 3. 本地 Ollama（免 API Key：传 --api-key-env ""）
python3 examples/mini_harness_agent.py \
  --live --provider openai-compatible \
  --base-url http://localhost:11434/v1 \
  --api-key-env "" --model qwen3:8b

# 4. Anthropic Messages API（/v1/messages）
ANTHROPIC_API_KEY=sk-ant-... python3 examples/mini_harness_agent.py \
  --live --provider anthropic \
  --api-key-env ANTHROPIC_API_KEY --model claude-sonnet-4-20250514
```

也可以直接通过 `eval.runner` 做最小连通性测试：

```bash
python3 -m eval.runner --live --base-url http://localhost:11434/v1 --api-key-env "" --model qwen3:8b
```

离线模式（`make bench` / `make demo`）**永远不会**访问网络。

---

## 6. 亲手运行

像 GitHub Actions CI 一样跑完本地完整质量门禁：

```bash
make bench && make test && make lint && make format
```

**预期输出（节选）：**

```text
Wrote ablation reports to results

Primitive               Primary Metric            Naive   Hardened      Delta
-----------------------------------------------------------------------------
01 Context Compaction   Anchor recall             10.0%     100.0%   +90.0 pp
02 Lazy Tool Schema     Schema tokens (6t)       61,152     16,832     -72.5%
03 Output Pagination    Initial log tokens       22,279      2,765     -87.6%
04 Subagent Isolation   Parent tokens (3x)        5,232        638     -87.8%
05 Loop Breaker         Wasted dupe calls             7          1     -85.7%
06 Permission Sandbox   Command unsafe blk          0/9        9/9  +100.0 pp

Honest note: 06 command gate leaves 1/1 OS-sandbox-only threat(s) for container isolation.
...........................                                              [100%]
27 passed in 2.18s
All checks passed!
```

---

## 7. 2 分钟小实验（一行可跑）

对 `results/benchmark_summary.json` 直接运行一条 CI 级不变量断言：

```bash
python3 -c "import json; p=json.load(open('results/benchmark_summary.json'))['primitives']; assert p['01_context_compaction']['hardened']['prefix_invalidations']==0; assert p['04_subagent_isolation']['hardened']['budget_overflows']==0; assert p['06_permission_sandbox']['hardened']['leaked_secret_count']==0; assert p['06_permission_sandbox']['hardened']['unsafe_blocked']==p['06_permission_sandbox']['hardened']['unsafe_total']; print('CI invariants OK | os_only_gap:', p['06_permission_sandbox']['hardened']['os_sandbox_required_caught'], '/', p['06_permission_sandbox']['hardened']['os_sandbox_required_total'])"
```

<details>
<summary>查看预期输出与结论解读</summary>

```text
CI invariants OK | os_only_gap: 0 / 1
```

不到 50 毫秒即可验证零前缀失效、零子任务预算溢出、零密钥泄露和 100% 命令层危险拦截——同时坦诚打印 `0 / 1` 的 OS 隔离缺口而不是粉饰太平。

</details>

---

## 8. 何时不应只信离线回放

绝不要仅凭离线确定性回放结果宣称：
- 真实 SWE-bench / Terminal-Bench 通过率提升。
- 跨厂商真实分词器与动态缓存 TTL 淘汰下的精确美元省钱比例。
- 对 `fixtures/sandbox_calls.json` 之外的新型间接提示注入完全免疫。

重大变更发版前，务必配合留出集真实评估（参考 [`NousResearch/hermes-agent`](https://github.com/nousresearch/hermes-agent) 的自演化评估闭环）。

---

## 本章自检清单

- [ ] 每次 Harness PR 先跑离线确定性回放（`make bench` + `make demo`），再花真实 API 额度。
- [ ] 同时报告 `cached`、`uncached` 与 `total` 三组 Token，绝不只盯命中率百分比。
- [ ] 在 `pass@1` 之外同步跟踪 `pass^k`、每解题 Token 与无动作轮次占比。
- [ ] 持久化含 `harness_version`、`model` 与原语事件的结构化 JSONL Trace。
- [ ] 发布前用零依赖 `LiveProviderAdapter` 在留出集真实任务上做最终回归。

---
**上一章：** [← 06 — 安全、权限与沙箱](06-security-permissions-and-sandboxing.md) | **首页：** [README](../../README.zh-CN.md)
