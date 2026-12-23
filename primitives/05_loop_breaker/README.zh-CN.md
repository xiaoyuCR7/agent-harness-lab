[English](README.md) | 简体中文

# 原语 05 — 循环熔断与重试控制（Loop Breaker）

对比**朴素盲目重试循环**（`naive.py`：`NaiveRetryLoop`）与**规范化参数指纹、重复错误检测、指数退避、预算上限与恢复提示注入**（`hardened.py`：`LoopBreaker`、`canonical_call_fingerprint`）。

## 为什么重要

对相同的失败调用做无限制重试——尤其是每轮 JSON 键顺序微调时——会产生死循环，白白消耗 Token 且毫无进展。

## `hardened.py` 的核心改进

1. **规范化指纹：** 对 `(tool, canonical_json(args))` 做哈希，即使键序或空格变化也能识别为重复调用。
2. **重复失败检测与退避：** 计算有界指数退避（`base * 2^(n-1)`，设上限）并附加可执行恢复提示，引导模型换思路。
3. **硬熔断器：** 达到 `max_identical_failures` 或 `token_budget` 后立即停机并返回明确 `stop_reason`（`make bench` 中浪费调用 `7 → 1`，浪费 Token `399 → 57`）。

## 何时不应使用

合法的只读轮询工具（如 CI 状态/健康检查）不应套用严格的重复调用熔断；此外，一旦工作区文件被修改，应重置对应测试命令的失败计数。

## 调用示例

```python
from primitives import load_primitive

hard_mod = load_primitive("05_loop_breaker", "hardened")
breaker = hard_mod.LoopBreaker(max_identical_failures=2, token_budget=2000)
```

---
**相关教程：** [05 — 控制循环、重试与预算](../../docs/zh-CN/05-control-loops-retries-and-budgets.md) | **首页：** [README](../../README.zh-CN.md)
