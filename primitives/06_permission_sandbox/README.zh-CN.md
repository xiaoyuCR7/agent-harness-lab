[English](README.md) | 简体中文

# 原语 06 — 权限沙箱与密钥脱敏（Permission Sandbox）

对比**无约束 Shell 执行**（`naive.py`：`NaiveSandbox`）与**5 阶段 `shlex` 默认拒绝策略门禁、工作区路径隔离、密钥脱敏及只追加审计日志**（`hardened.py`：`PermissionSandbox`、`SandboxDecision`、`AuditEntry`、`redact_secrets`）。

## 为什么重要

仅靠提示词的安全警告在间接提示注入面前极易失效。生产级 Harness 必须在工具层执行确定性边界——拦截 `&&` / `$(...)` 等串联绕过、把路径限制在工作区内、在输出回填模型前脱敏凭证，并记录每次决策。

## `hardened.py` 的核心改进

1. **工作区路径隔离：** 同时解析 `target_path` 与 `cat`/`ls` 命令参数中的软链与 `..` 穿越。
2. **元字符拦截 + `shlex` argv 白名单：** 拦截 `&&`、`||`、`;`、`|`、`` ` ``、`$(`、`<`、`>`、`\n`，以分词后 `argv` 校验替代脆弱的字符串前缀匹配（`make bench` 中命令层危险拦截 `0/9 → 9/9`，误报 `0/6`）。
3. **输出密钥脱敏：** 在已放行的工具输出回填模型上下文前脱敏 API Key、Token 与云密钥（密钥泄露 `1 → 0`，脱敏 `2` 处）。
4. **结构化审计日志与诚实边界：** 记录全部 `15/15` 次决策，并坦诚报告命令门禁对 OS 级威胁的捕获率为 **`0/1`**（例如运行不可信仓库里的 `pytest -q tests/test_untrusted_plugin.py`）。

## 何时不能仅依赖本原语

Python 层的 `shlex`/正则分类器只是**策略门禁**，不等同于完整的操作系统隔离。运行不可信代码时应配合 Docker（`--network=none --read-only`）、`bwrap` 或微虚拟机，并为非 Shell 类 MCP 工具设置独立边界。

## 调用示例

```python
from primitives import load_primitive

hard_mod = load_primitive("06_permission_sandbox", "hardened")
sandbox = hard_mod.PermissionSandbox(workspace_root="/path/to/repo")
```

---
**相关教程：** [06 — 安全、权限与沙箱](../../docs/zh-CN/06-security-permissions-and-sandboxing.md) | **首页：** [README](../../README.zh-CN.md)
