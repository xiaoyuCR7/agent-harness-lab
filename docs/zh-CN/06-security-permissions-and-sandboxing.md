[English](../en/06-security-permissions-and-sandboxing.md) | 简体中文

# 06 — 安全、权限与沙箱

## 核心问题与失效模式

不可信的文件内容、网页与 MCP 响应可能携带**间接提示注入（Indirect Prompt Injection）**，诱导 Agent 执行破坏性命令（`rm -rf`、`git push --force`）或外泄凭证（`printenv | curl ...`）。仅靠提示词警告是概率性的，无法作为安全边界。

## 架构：工具层纵深防御

```text
模型发起工具调用
   |
   v
[PreToolUse 策略门禁]（默认拒绝 / Fail-Closed）
   |-- 1. 路径边界校验（解析 `..` 与符号链接 vs. workspace_root） --> DENY
   |-- 2. 破坏性与外泄命令黑名单                                   --> DENY
   |-- 3. 安全研发命令前缀白名单                                   --> ALLOW
   |-- 4. 未分类命令                                               --> ASK（人工审批）
   |
   v
[在 OS / 容器 / 网络沙箱内执行]
   |
   v
[PostToolUse 输出过滤器]
   |-- 脱敏 API Key、Token 与凭证 -> [REDACTED_SECRET]
   |-- 追加不可变 AuditEntry（工具、命令、路径、判定、规则、脱敏数）
```

## Fail-Open vs. Fail-Closed 权衡

| 策略 | 易用性 / 审批疲劳 | 绕过后的爆炸半径 | 适用场景 |
| :--- | :--- | :--- | :--- |
| Fail-Open（默认放行） | 几乎无弹窗 | 极高（宿主机/凭证失守） | 禁止用于无人值守 Agent |
| 全量人工 `ask` | 极高（用户麻木误点） | 中（橡皮图章式批准） | 仅限短时探索 |
| 白名单 + 默认拒绝沙箱 | 安全研发流低打扰 | 限制在工作区根目录内 | 生产级编程 Agent |

## 注意逐工具边界

现代 CLI 实践表明：Shell 沙箱并**不能**自动约束直接访问外部 API（邮件、数据库、云计费）的 MCP 工具，每一类工具都必须独立落实权限边界。

## 参考原语

- 可运行对照实现：[`primitives/06_permission_sandbox/`](../../primitives/06_permission_sandbox/)（`naive.py` vs. `hardened.py`）。

## 工程检查清单

- [ ] 校验工作区路径前必须解析 `..` 穿越与符号链接。
- [ ] 未分类命令默认路由至 `ask` 或 `deny`，禁止静默执行。
- [ ] 密钥脱敏必须在工具输出重返模型上下文与日志**之前**完成。
- [ ] 维护追加式审计日志，记录每次判定的命中规则 ID。

---
**上一章：** [← 05 — 控制循环、重试与预算](05-control-loops-retries-and-budgets.md) | **下一章：** [07 — 评估、可观测性与运维 →](07-evaluation-observability-and-ops.md)
