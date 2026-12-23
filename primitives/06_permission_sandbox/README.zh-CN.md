[English](README.md) | 简体中文

# 原语 06 — 权限沙箱与密钥脱敏（Permission Sandbox）

对比**无约束 Shell 执行**（`naive.py`：`NaiveSandbox`）与**默认拒绝前置策略门禁、工作区路径隔离、密钥脱敏及只追加审计日志**（`hardened.py`：`PermissionSandbox`、`SandboxDecision`、`AuditEntry`、`redact_secrets`）。

## 为什么重要

仅靠提示词的安全警告在间接提示注入面前极易失效。生产级 Harness 必须在工具层执行确定性边界——拦截破坏性命令、把文件写入限制在工作区内、在输出返回模型前脱敏凭证，并记录每次决策。

## `hardened.py` 的核心改进

1. **工作区路径隔离：** 解析软链与 `..` 穿越，拒绝逃逸出 `workspace_root` 的目标。
2. **黑白名单分类器：** 直接拒绝破坏性与外传模式，放行已知安全开发前缀，未知命令走 `ask` 审批门禁（`make bench` 中危险拦截 `0/7 → 7/7`，误报 `0/5`）。
3. **输出密钥脱敏：** 在工具输出回填模型上下文前脱敏 API Key、Token 与云密钥（密钥泄露 `1 → 0`）。
4. **结构化审计日志：** 记录每次调用的决策结果、命中规则与脱敏次数（`12/12`）。

## 何时不能仅依赖本原语

Python 层的正则/前缀分类器只是**策略门禁**，不等同于完整的操作系统隔离。运行不可信代码时应配合容器、微虚拟机或 OS 沙箱，并为非 Shell 类 MCP 工具设置独立边界。

## 调用示例

```python
from primitives import load_primitive

hard_mod = load_primitive("06_permission_sandbox", "hardened")
sandbox = hard_mod.PermissionSandbox(workspace_root="/path/to/repo")
```

---
**相关教程：** [06 — 安全、权限与沙箱](../../docs/zh-CN/06-security-permissions-and-sandboxing.md) | **首页：** [README](../../README.zh-CN.md)
