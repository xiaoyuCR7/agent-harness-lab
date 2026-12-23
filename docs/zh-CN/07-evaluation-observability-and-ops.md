[English](../en/07-evaluation-observability-and-ops.md) | 简体中文

# 07 — 评估、可观测性与运维

> **核心信条：** *在为线上噪音付费前，先离线把每个权衡的正反两面量清楚。*

> **本章你将学到：** 如何区分总 Token 与缓存命中率、如何把线上故障映射到具体 Harness 原语，以及如何设置回归门禁。  
> **跳过本章的典型症状：** 凭感觉改提示词导致 Token 翻倍、前缀失效飙升或尾部报错被静默砍掉，却毫无察觉。

## 核心问题与失效模式

很多团队凭感觉改提示词或 Harness（“感觉变快了”），结果在通过率不变的情况下悄悄引入退化——Token 消耗翻倍、缓存前缀被击穿、或尾部报错被静默丢弃。

## 架构：离线回放 + 量化消融流水线

```text
录制夹具（Fixtures / Cassettes）
   |
   +--> Naive 实现    --+
   +--> Hardened 实现 --+--> 统一运行器 (eval/runner.py)
                               |-- 累计与去重 Token
                               |-- 缓存前缀复用率与失效次数
                               |-- 召回率 / 拦截率 / 误报率
                               v
                        results/（JSON + Markdown 表 + SVG 图）
                               |
                               v
                        CI 回归门禁（pytest + ruff + bench 校验）
```

## Token 去重与诚实度量

- 必须区分**发送总 Token**、**命中缓存的前缀 Token** 与**新增非缓存 Token**。切勿在总 Token 暴涨时把更高的*缓存命中率*当成优化成果（见 `02_lazy_tool_schema`：复用率 `83.1% → 75.2%`，总 Token 却减少 `-72.5%`）。
- 同时报告每个权衡的**正反两面**：
  - 上下文压缩（`01`）：锚点召回（`10.0% → 100.0%`） **vs.** 检查点 Token 开销（`968 → 1,149`）。
  - 延迟工具加载（`02`）：累计 Token（`61,152 → 16,832`） **vs.** 检索轮次与前缀复用率。
  - 权限沙箱（`06`）：危险调用拦截（`0/7 → 7/7`） **vs.** 安全命令误报（`0/5`）。
- 明确区分离线回放与真实 LLM 评估：离线回放零成本验证 *Harness 机制*；真实评估（见 `eval/metrics.py` 的 `LiveProviderAdapter`）验证 *模型行为与真实账单*。

## 生产故障分类表

| 故障类别 | 典型根因 | 核心 Harness 缓解原语 |
| :--- | :--- | :--- |
| 约束漂移 | 滑动窗口丢弃早期规则 | 结构化压缩 + 锚点水合（`01`） |
| 前缀抖动 | 易变元数据或工具 JSON 未排序 | 冻结前缀 + 规范化序列化（`01`, `02`） |
| 尾部盲区 | 静默截断工具输出 | 首尾预览 + 落盘句柄 + 游标（`03`） |
| 上下文膨胀 | 子任务日志直接倾倒进父线程 | 隔离子栈 + 有界交接包（`04`） |
| 死循环 | 相同失败调用盲目重试 | 参数指纹 + 熔断器（`05`） |
| 边界逃逸 | 注入下仅靠提示词防御 | 默认拒绝沙箱 + 密钥脱敏（`06`） |

## 亲手运行

```bash
make bench && make test && make lint
```

**预期输出（尾部）：**

```text
Wrote ablation reports to results
................                                                         [100%]
16 passed in 0.94s
All checks passed!
```

## 2 分钟小实验

用 Python 对 `results/benchmark_summary.json` 写一条断言（例如 `prefix_invalidations == 0`），感受如何把 `make bench` 直接当作 CI 的快速回归门禁。

## 何时不应只信离线回放

绝不要用离线确定性回放结果去宣称真实任务通过率提升、精确美元省钱比例，或对新型提示注入完全免疫。重大变更上线前请配合留出集真实评估（参考 [`NousResearch/hermes-agent`](https://github.com/nousresearch/hermes-agent) 的自演化评估思路）。

## 本章自检清单

- [ ] 每次 Harness PR 先跑确定性离线消融（`make bench`），再花真实 API 额度。
- [ ] 在每份基准 JSON 中固定记录模型 ID、Harness 版本与夹具信息。
- [ ] 为失败路径编写独立单测（非法句柄抛 `KeyError`、路径穿越 `deny`、熔断停机原因）。
- [ ] 在线上 Trace 中持续监控无动作轮次、前缀失效尖峰与密钥脱敏次数。

---
**上一章：** [← 06 — 安全、权限与沙箱](06-security-permissions-and-sandboxing.md) | **首页：** [README](../../README.zh-CN.md)
