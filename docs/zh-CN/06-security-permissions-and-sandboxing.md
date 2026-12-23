[English](../en/06-security-permissions-and-sandboxing.md) | 简体中文

# 06 — 安全、权限与沙箱

## 核心问题与失效模式

不可信的文件内容、网页与 MCP 响应可能携带**间接提示注入**，诱导 Agent 执行破坏性命令（`rm -rf`、`git push --force`）或泄露密钥（`printenv | curl ...`）。仅靠提示词警告是概率性的，极易被绕过。

## 架构：工具层纵深防御

```text
模型工具调用
   |
   v
[PreToolUse (Claude Code) / BeforeTool (Gemini CLI) 门禁]（默认拒绝 / Fail-Closed）
   |-- 1. 路径边界校验（解析软链 / `..` 越界）  --> DENY
   |-- 2. 破坏性 / 外传命令黑名单匹配           --> DENY
   |-- 3. 安全开发命令前缀白名单                --> ALLOW
   |-- 4. 未分类未知命令                        --> ASK（人工审批门禁）
   |
   v
[在 OS / 容器 / 网络沙箱内执行]
   |
   v
[PostToolUse / AfterTool 输出过滤器]
   |-- 脱敏 API Key、Token、凭证 -> [REDACTED_SECRET]
   |-- 追加不可变 AuditEntry（工具、命令、路径、决策、命中规则、脱敏次数）
```

在本仓离线基准（`06_permission_sandbox`）中，危险调用拦截率从 `0/7` 提升到 `7/7`（`+100.0 pp`），误报 `0/5`，审计日志 `12/12`，密钥泄露从 `1` 降至 `0`（共脱敏 `2` 处）。

## Fail-Open vs. Fail-Closed 权衡

| 策略 | 易用性 / 审批疲劳 | 绕过后的爆炸半径 | 适用场景 |
| :--- | :--- | :--- | :--- |
| Fail-open（默认放行） | 几乎无弹窗 | 极大（宿主机/凭证泄露） | 绝不用于无人值守 Agent |
| 一刀切人工 `ask` | 疲劳度极高（用户不再细看） | 中等（橡皮图章式盲点确认） | 仅限短时探索 |
| 白名单 + Fail-Closed 沙箱 | 常用开发命令无感放行 | 限制在工作区根目录内 | 生产级编程 Agent |

## 注意逐工具与宿主机级边界

- Shell 沙箱**不会**自动保护直连外部 API（邮箱、数据库、云账单）的 MCP 工具，每类工具都需要独立边界。
- Python 层的正则/前缀分类器（如本仓 `PermissionSandbox`）属于**教学级策略门禁**，不等同于完整的操作系统隔离。生产环境运行不可信代码时，应配合容器、微虚拟机或 OS 沙箱（这也是 [Pi](https://github.com/earendil-works/pi) 官方不内置权限系统时给出的推荐方案）。

## 参考原语

- 可运行对比：[`primitives/06_permission_sandbox/`](../../primitives/06_permission_sandbox/README.zh-CN.md)（`NaiveSandbox` vs. `PermissionSandbox`、`SandboxDecision`、`AuditEntry`、`redact_secrets`）。

## 工程检查清单

- [ ] 校验路径前先解析 `..` 穿越与符号链接。
- [ ] 对未知命令默认 `ask` 或 `deny`，绝不静默执行。
- [ ] 在工具输出重新进入模型上下文或日志前先做密钥脱敏。
- [ ] 维护只追加审计日志，记录每次决策的命中规则 ID。

---
**上一章：** [← 05 — 控制循环、重试与预算](05-control-loops-retries-and-budgets.md) | **下一章：** [07 — 评估、可观测性与运维 →](07-evaluation-observability-and-ops.md)
