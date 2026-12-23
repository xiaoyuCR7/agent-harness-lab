[English](README.md) | 简体中文

# 原语 05 — 循环熔断与重试控制（Loop Breaker）

对比**朴素盲目重试循环**（`naive.py`）与**规范化参数指纹、重复错误检测、指数退避、预算上限与恢复提示注入**（`hardened.py`）。

## 为什么重要

在参数键值顺序微调或输出重复报错时盲目重试，会形成典型的“死循环（doom loop）”，在无实质进展的情况下持续烧毁 Token。

## `hardened.py` 的核心改进

1. **规范化指纹：** 对 `(tool, canonical_json(args))` 做 SHA-256 指纹计算，忽略 JSON 键顺序与空白差异。
2. **重复错误检测与退避：** 计算有界指数退避序列并注入可执行的恢复提示，引导 Agent 改变策略。
3. **硬熔断器：** 达到 `max_identical_failures` 或 `token_budget` 后立即阻断并返回明确的 `stop_reason`。
