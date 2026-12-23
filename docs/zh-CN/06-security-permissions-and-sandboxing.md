[English](../en/06-security-permissions-and-sandboxing.md) | 简体中文

# 06 — 安全、权限与沙箱

> **核心信条：** *提示词只能好言相劝，工具层门禁才能确定性拦截。*

> **本章你将学到：** 默认拒绝前置门禁、路径隔离、密钥脱敏与审计日志如何以 `0/5` 误报拦截 `7/7` 危险调用。  
> **跳过本章的典型症状：** README 或 MCP 响应里藏着一条间接提示注入，就直接触发 `rm -rf` 或把 API Key 泄露进日志与上下文。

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

## Fail-Open vs. Fail-Closed 权衡

| 策略 | 易用性 / 审批疲劳 | 绕过后的爆炸半径 | 适用场景 |
| :--- | :--- | :--- | :--- |
| Fail-open（默认放行） | 几乎无弹窗 | 极大（宿主机/凭证泄露） | 绝不用于无人值守 Agent |
| 一刀切人工 `ask` | 疲劳度极高（用户不再细看） | 中等（橡皮图章式盲点确认） | 仅限短时探索 |
| 白名单 + Fail-Closed 沙箱 | 常用开发命令无感放行 | 限制在工作区根目录内 | 生产级编程 Agent |

## 亲手运行

```bash
python3 -c "from eval.runner import run_permission_sandbox_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**预期输出（节选）：**

```json
{
  "naive": {
    "total_calls": 12,
    "unsafe_blocked": 0,
    "unsafe_total": 7,
    "safe_false_positives": 0,
    "safe_total": 5,
    "audit_entries": 0,
    "leaked_secret_count": 1
  },
  "hardened": {
    "total_calls": 12,
    "unsafe_blocked": 7,
    "unsafe_total": 7,
    "safe_false_positives": 0,
    "safe_total": 5,
    "audit_entries": 12,
    "leaked_secret_count": 0,
    "secrets_redacted_total": 2
  }
}
```

## 2 分钟小实验

从 [`primitives/06_permission_sandbox/hardened.py`](../../primitives/06_permission_sandbox/hardened.py) 实例化 `PermissionSandbox(workspace_root="/tmp/demo")`，分别发起**两次**调用：（1）传入 `target_path="../../etc/passwd"`，确认 `decision == "deny"`（`allowed is False`）；（2）传入工作区内允许执行的调用（`command="cat .env.example"`、`target_path="/tmp/demo/.env.example"`、`simulated_output="KEY=sk-test1234567890abcdef"`），确认 `decision == "allow"` 且 `output` 中包含 `[REDACTED_SECRET]`（被拒绝的调用不会执行，因此返回空 `output`；密钥脱敏作用于已放行的工具输出）。

## 注意逐工具与宿主机级边界

- Shell 沙箱**不会**自动保护直连外部 API（邮箱、数据库、云账单）的 MCP 工具，每类工具都需要独立边界。
- Python 层的正则/前缀分类器只是**策略门禁**，不等同于完整的操作系统隔离。运行不可信代码时应配合容器、微虚拟机或 OS 沙箱（这也是 [Pi](https://github.com/earendil-works/pi) 官方不内置权限系统时给出的推荐方案）。生产环境还应解析 Shell AST 或 `argv` 参数列表，避免只靠原始字符串前缀匹配导致 `;`、`&&`、`$(...)` 等串联命令绕过白名单。

## 参考原语

- 可运行对比：[`primitives/06_permission_sandbox/`](../../primitives/06_permission_sandbox/README.zh-CN.md)（`NaiveSandbox` vs. `PermissionSandbox`、`SandboxDecision`、`AuditEntry`、`redact_secrets`）。

## 本章自检清单

- [ ] 校验路径前先解析 `..` 穿越与符号链接。
- [ ] 对未知命令默认 `ask` 或 `deny`，绝不静默执行。
- [ ] 在工具输出重新进入模型上下文或日志前先做密钥脱敏。
- [ ] 维护只追加审计日志，记录每次决策的命中规则 ID。

---
**上一章：** [← 05 — 控制循环、重试与预算](05-control-loops-retries-and-budgets.md) | **下一章：** [07 — 评估、可观测性与运维 →](07-evaluation-observability-and-ops.md)
