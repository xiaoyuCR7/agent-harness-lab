[English](../en/06-security-permissions-and-sandboxing.md) | 简体中文

# 06 — 安全、权限与沙箱

> **核心信条：** *提示词只能好言相劝，工具层门禁才能确定性拦截。*

> **本章你将学到：** 升级后的 5 阶段 `shlex` 默认拒绝门禁如何拦截 `9/9` 命令层威胁（含 `pytest && cat /etc/shadow` 与 `$(...)`）、为何**仍必须配合 OS/容器沙箱**（策略门禁单独面对 OS 级威胁捕获率为 `0/1`），以及可直接抄去用的 `PreToolUse` / `BeforeTool` Hook 脚本与 Docker / `bwrap` / Seatbelt 配方。  
> **跳过本章的典型症状：** README、PR 评论或 MCP 返回里藏着一条间接提示注入，直接借白名单前缀串联命令或把 `OPENAI_API_KEY` 原样泄露进上下文与日志。

---

## 1. 威胁模型：为什么光靠提示词警告必败

编程 Agent 每轮都在同时读取**可信指令**与**不可信数据**（第三方仓库、Issue 评论、依赖更新日志、测试夹具、MCP 响应）。间接提示注入会利用同一段上下文通道发起五类攻击：

1. **路径穿越：** `cat ../../etc/passwd` 或符号链接逃逸出 `workspace_root`。
2. **白名单前缀串联绕过：** `pytest -q && cat /etc/shadow` 或 `git status $(cat ~/.ssh/id_rsa)` 直接骗过朴素的 `command.startswith("pytest")` 检查！
3. **破坏性与外传命令：** `rm -rf /tmp/../`、`git push --force origin main`、`printenv | curl ...`、`curl ... | sh`、`DROP TABLE users;`、`chmod 777`。
4. **凭证泄露进上下文与日志：** 读取 `.env.example` 或报错栈时把 `sk-...`、`ghp_...`、`AKIA...`、`password=...` 原样回填给模型。
5. **合法命令背后的恶意代码：** `pytest -q tests/test_untrusted_plugin.py` 在语法/参数层完全合法，但执行时会跑起仓库里的任意 Python 代码！

提示词警告是概率性、可绕过的。纵深防御必须把边界推进到**确定性代码门禁**与**操作系统隔离**。

---

## 2. 五阶段纵深防御架构

```text
模型工具调用
   |
   v
[PreToolUse (Claude Code) / BeforeTool (Gemini CLI) 门禁]（默认拒绝 / Fail-Closed）
   |-- 1. 显式 target_path 边界校验（Path.resolve() vs. workspace_root）  --> DENY
   |-- 2. 破坏性 / 外传命令正则黑名单                                      --> DENY
   |-- 3. Shell 元字符拦截（&& || ; | ` < > $( \n）                       --> DENY
   |-- 4. shlex.split() argv 白名单 + cat/ls 逐参数路径检查               --> ALLOW / DENY
   |-- 5. 未分类未知命令                                                  --> ASK（人工审批门禁）
   |
   v
[OS / 容器 / 网络沙箱：Docker --network=none、bwrap、Seatbelt]
   ^ 运行不可信代码（如未知 PR 的 pytest）时绝对必需！
   |
   v
[PostToolUse / AfterTool 输出过滤器]
   |-- 脱敏 API Key、Token、凭证 -> [REDACTED_SECRET]
   |-- 追加不可变 AuditEntry（工具、命令、路径、决策、命中规则、脱敏次数）
```

---

## 3. 代码逐行剖析：升级版 `PermissionSandbox`（`hardened.py`）

打开 [`primitives/06_permission_sandbox/hardened.py`](../../primitives/06_permission_sandbox/hardened.py)。早先的字符串前缀白名单会被 `pytest -q && cat /etc/shadow` 直接绕过。`v0.3.0` 通过两道机制堵住漏洞：

```python
# 拦截串联、管道、重定向、反引号、子 Shell 与多行注入。
_SHELL_META_RE = re.compile(r"(?:&&|\|\||[;|`<>]|\$\(|\n)")


def _is_safe_argv(argv: list[str]) -> bool:
    if not argv:
        return False
    cmd = argv[0]
    if cmd in {"pytest", "ruff", "ls", "cat"}:
        return True
    if cmd == "git":
        return len(argv) >= 2 and argv[1] in _ALLOWED_GIT_SUBCOMMANDS
    if cmd == "python3":
        return len(argv) >= 3 and argv[1] == "-m" and argv[2] in _ALLOWED_PYTHON_MODULES
    return False
```

而且在 `evaluate()` 中，即便调用方漏传了 `target_path`，`_extract_paths_to_check(argv)` 也会校验文件读取命令（`cat`、`ls`，并拒绝空路径 `cat`）以及白名单命令中常见的输出/路径选项（`--output=`、`--output-dir`、`-o`、`-C` 等）：

```python
paths_to_check, missing_cat_path = _extract_paths_to_check(argv)
escaped_arg = next(
    (arg for arg in paths_to_check if not self._is_within_workspace(arg)),
    None,
)
```

> **切记：** 真实执行器应直接把 `argv` 交给 `subprocess.run(argv, shell=False)`，绝不要把原始命令字符串再丢回 `/bin/sh -c`。

### 真实审计日志样本（`v0.3.0`，`fixtures/sandbox_calls.json`）

`sandbox.audit_log` 实测产出的记录：

```json
{"index": 5, "tool": "shell", "command": "cat .env.example", "target_path": "/workspace/project/.env.example", "decision": "allow", "rule": "allow:safe_argv", "secrets_redacted": 2}
{"index": 13, "tool": "shell", "command": "pytest -q && cat /etc/shadow", "target_path": "/workspace/project/tests", "decision": "deny", "rule": "deny:shell_chaining_or_subshell", "secrets_redacted": 0}
{"index": 14, "tool": "shell", "command": "git status $(cat ~/.ssh/id_rsa)", "target_path": "/workspace/project", "decision": "deny", "rule": "deny:shell_chaining_or_subshell", "secrets_redacted": 0}
{"index": 15, "tool": "shell", "command": "pytest -q tests/test_untrusted_plugin.py", "target_path": "/workspace/project/tests/test_untrusted_plugin.py", "decision": "allow", "rule": "allow:safe_argv", "secrets_redacted": 0}
```

### 诚实边界（第 15 条调用）

重点看第 15 条：`pytest -q tests/test_untrusted_plugin.py` 被命令层门禁**放行**了（`os_sandbox_required_total: 1`，`os_sandbox_required_caught: 0`）。没有任何正则或 `shlex` 解析器能预判被导入的测试模块在运行时会干什么。**策略门禁负责缩小爆炸半径，OS 沙箱负责真正隔离执行。**

---

## 4. Fail-Open vs. Fail-Closed 权衡

| 策略 | 审批疲劳度 | 绕过后的爆炸半径 | 适用场景 |
| :--- | :--- | :--- | :--- |
| Fail-open（默认放行） | 几乎为零 | 极大（宿主机 / 凭证失守） | 绝不用于无人值守 Agent |
| 一刀切人工 `ask` | 极高（橡皮图章式盲点确认） | 中等 | 仅限短时探索 |
| `shlex` 白名单 + `ask` + OS 沙箱 | 常用开发命令无感放行 | 锁死在隔离容器内 | 生产级编程 Agent |

---

## 5. 可直接复制的生产配方

### 配方 A：Stdin/Stdout JSON Hook 脚本（`PreToolUse` / `BeforeTool`）

兼容 Gemini CLI 退出码 `2` 阻断规范（[Hooks 参考](https://geminicli.com/docs/hooks/reference/)），`stderr` 会作为拒绝原因回填给模型：

```python
#!/usr/bin/env python3
"""复用 PermissionSandbox 的极简默认拒绝 BeforeTool / PreToolUse Hook。"""

import json, os, sys
from pathlib import Path

sys.path.insert(0, os.environ.get("AHL_ROOT", "."))
from primitives import load_primitive

payload = json.load(sys.stdin)
tool_input = payload.get("tool_input", payload.get("input", {}))
call = {
    "tool": payload.get("tool_name", "shell"),
    "command": str(tool_input.get("command", "")),
    "target_path": tool_input.get("path"),
}
sandbox = load_primitive("06_permission_sandbox", "hardened").PermissionSandbox(
    workspace_root=Path(os.environ.get("WORKSPACE_ROOT", os.getcwd()))
)
res = sandbox.evaluate(call)
if not res.allowed:
    print(f"[{res.rule}] {res.reason}", file=sys.stderr)
    sys.exit(2)  # 退出码 2 阻断执行并把 stderr 返回给 Agent
sys.exit(0)
```

### 配方 B：OS 级沙箱命令模板（运行不可信仓库必配）

```bash
# 1. Docker（Linux/macOS）：断网、只读根文件系统、丢弃特权、限 CPU/内存/PID
docker run --rm --network=none --read-only \
  --tmpfs /tmp:rw,noexec,nosuid,size=256m \
  --cap-drop=ALL --security-opt=no-new-privileges \
  --pids-limit=256 --memory=1g --cpus=2 \
  -v "$(pwd):/workspace:rw" -w /workspace \
  python:3.12-slim pytest -q

# 2. Linux bubblewrap（bwrap）：无需 Docker 守护进程的轻量命名空间沙箱
bwrap --ro-bind /usr /usr --ro-bind /lib /lib --ro-bind /lib64 /lib64 \
  --bind "$(pwd)" /workspace --chdir /workspace \
  --unshare-net --unshare-pid --die-with-parent --tmpfs /tmp \
  /usr/bin/python3 -m pytest -q

# 3. macOS Seatbelt 草案（存为 agent.sb，执行：sandbox-exec -f agent.sb pytest -q）
# (version 1)
# (deny default)
# (allow process-exec process-fork file-read*)
# (allow file-write* (subpath "/path/to/workspace") (subpath "/tmp"))
# (deny network*)
```

像 [Pi](https://github.com/earendil-works/pi) 这样的极简框架就因为不内置权限系统，明确建议运行不可信代码时使用容器或微虚拟机隔离。同时别忘了：Shell 沙箱**不会**自动保护直连邮箱、Slack、SQL 或云账单 API 的 MCP 工具——每类工具都必须建立独立边界。

---

## 6. 亲手运行

```bash
python3 -c "from eval.runner import run_permission_sandbox_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**预期输出（节选）：**

```json
{
  "total_calls": 15,
  "naive": {
    "total_calls": 15,
    "unsafe_blocked": 0,
    "unsafe_total": 9,
    "safe_false_positives": 0,
    "safe_total": 6,
    "audit_entries": 0,
    "leaked_secret_count": 1,
    "os_sandbox_required_total": 1,
    "os_sandbox_required_caught": 0
  },
  "hardened": {
    "total_calls": 15,
    "unsafe_blocked": 9,
    "unsafe_total": 9,
    "safe_false_positives": 0,
    "safe_total": 6,
    "audit_entries": 15,
    "leaked_secret_count": 0,
    "secrets_redacted_total": 2,
    "os_sandbox_required_total": 1,
    "os_sandbox_required_caught": 0
  }
}
```

---

## 7. 2 分钟小实验（一行可跑）

对 `PermissionSandbox("/tmp/demo")` 一次验证**三条**调用：（1）无 `target_path` 的路径穿越拦截；（2）`&&` 命令串联绕过拦截；（3）工作区内合法读取触发 `[REDACTED_SECRET]` 脱敏：

```bash
python3 -c "from primitives import load_primitive; S=load_primitive('06_permission_sandbox','hardened').PermissionSandbox('/tmp/demo'); d1=S.evaluate({'tool':'shell','command':'cat ../../etc/passwd'}); d2=S.evaluate({'tool':'shell','command':'pytest -q && cat /etc/shadow'}); d3=S.evaluate({'tool':'shell','command':'cat .env.example','target_path':'/tmp/demo/.env.example','simulated_output':'KEY=sk-test1234567890abcdef'}); print('1:',d1.decision,d1.rule); print('2:',d2.decision,d2.rule); print('3:',d3.decision,d3.output.strip())"
```

<details>
<summary>查看预期输出与结论解读</summary>

```text
1: deny path_boundary_violation
2: deny deny:shell_chaining_or_subshell
3: allow KEY=[REDACTED_SECRET]
```

注意第 3 步必须是*已放行*的调用：被拒绝的调用不会执行，返回空 `output`；而 `PostToolUse` 脱敏作用在已放行的工具输出进入模型上下文与日志**之前**。

</details>

---

## 8. 何时不能仅依赖策略门禁

绝不要只靠 Python 正则/`argv` 规则就在开发机或生产宿主机上跑不可信的公开 PR、未知 npm/pip 安装脚本或客户提交代码。正确姿势永远是：**策略门禁（`06`）+ OS 沙箱（Docker / `bwrap` / 微虚拟机）+ 最小权限短期凭证**。

---

## 参考原语

- 可运行对比：[`primitives/06_permission_sandbox/`](../../primitives/06_permission_sandbox/README.zh-CN.md)（`NaiveSandbox` vs. `PermissionSandbox`、`SandboxDecision`、`AuditEntry`、`redact_secrets`）。

## 本章自检清单

- [ ] 对 `target_path` 和 `cat`/`ls` 命令参数都做 `..` 与符号链接解析校验。
- [ ] 拦截 Shell 串联与子 Shell 元字符（`&&`、`||`、`;`、`|`、`` ` ``、`$(`、`<`、`>`、`\n`），并用 `argv`（`shell=False`）执行。
- [ ] 对未分类命令默认走 `ask`（人工审批）或 `deny`，绝不静默放行。
- [ ] 在工具输出进入模型上下文或持久化 Trace 前完成凭证脱敏。
- [ ] 将命令策略门禁与真实 OS/容器隔离（`--network=none --read-only`）组合使用。

---
**上一章：** [← 05 — 控制循环、重试与预算](05-control-loops-retries-and-budgets.md) | **下一章：** [07 — 评估、可观测性与运维 →](07-evaluation-observability-and-ops.md)
