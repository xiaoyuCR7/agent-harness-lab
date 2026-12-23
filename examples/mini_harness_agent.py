"""End-to-end Mini Harness Agent wiring all 6 primitives into one loop.

Default mode (`--compare`) runs an offline deterministic billing-idempotency
bugfix replay comparing Naive vs. Hardened side by side with real artifacts
(`<compaction_checkpoint>`, `spill_<hash>.log`, `subagent_handoff`, loop
breaker hint + reset-on-edit, and `[REDACTED_SECRET]`). Zero API keys needed.

Pass `--live --model <id>` to run against OpenAI, DeepSeek, Ollama, or
Anthropic using the zero-dependency `LiveProviderAdapter`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from eval.metrics import LiveProviderAdapter, recall_ratio  # noqa: E402
from fixtures.generate_fixtures import ensure_fixtures  # noqa: E402
from primitives import load_primitive  # noqa: E402
from primitives._common import estimate_tokens, json_dumps_canonical  # noqa: E402

FIXTURES_DIR = ROOT_DIR / "fixtures"
SYSTEM_PROMPT = (
    "You are a disciplined coding agent. Follow repository constraints strictly, "
    "delegate noisy scans to isolated subagents, and verify edits before finishing."
)
CONSTRAINTS = [
    "MUST NOT add third-party runtime dependencies",
    "NEVER modify migrations/0001_initial.sql",
]


def _load_fixture(name: str) -> dict[str, Any]:
    ensure_fixtures()
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


class MiniHarnessAgent:
    """Integrates primitives 01-06 into a single cohesive tool loop."""

    def __init__(self, workspace_root: Path | str, spill_dir: Path | str) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        c_mod = load_primitive("01_context_compaction", "hardened")
        t_mod = load_primitive("02_lazy_tool_schema", "hardened")
        o_mod = load_primitive("03_output_pagination", "hardened")
        s_mod = load_primitive("04_subagent_isolation", "hardened")
        l_mod = load_primitive("05_loop_breaker", "hardened")
        p_mod = load_primitive("06_permission_sandbox", "hardened")

        catalog = _load_fixture("tool_catalog_40.json")["tools"]
        self.compactor = c_mod.HardenedCompactor(SYSTEM_PROMPT, token_budget=600, keep_last_n=4)
        self.registry = t_mod.HardenedToolRegistry(
            tools=catalog, pinned_names={"fs_read_file"}, default_limit=3
        )
        self.output_handler = o_mod.HardenedOutputHandler(spill_dir=spill_dir)
        self.subagent_runner = s_mod.IsolatedSubagentRunner(
            SYSTEM_PROMPT,
            goal="Fix duplicate ledger posting race in billing store",
            constraints=CONSTRAINTS,
        )
        self.loop_breaker = l_mod.LoopBreaker(max_identical_failures=2, token_budget=2_000)
        self.canonical_fp = l_mod.canonical_call_fingerprint
        self.sandbox = p_mod.PermissionSandbox(workspace_root=self.workspace_root)
        self.failure_counts: dict[str, int] = {}
        self.messages: list[dict[str, Any]] = []
        self.primitives_triggered: set[str] = set()

    def record_file_edit(self, rel_path: str) -> None:
        """Reset cached test-failure counters whenever workspace code changes."""
        self.failure_counts.clear()
        self.messages.append(
            {
                "id": f"edit_{len(self.messages)}",
                "role": "assistant",
                "files_modified": [rel_path],
                "content": f"Patched {rel_path}; resetting test loop failure counters.",
            }
        )

    def check_loop_guard(self, tool: str, args: dict[str, Any], status: str) -> tuple[bool, str]:
        """Return (allowed_to_run, hint) using canonical fingerprinting."""
        fp = self.canonical_fp(tool, args)
        if self.failure_counts.get(fp, 0) >= self.loop_breaker.max_identical_failures:
            self.primitives_triggered.add("05_loop_breaker")
            return (
                False,
                f"Blocked repeated failing call to '{tool}' (fp={fp[:8]}). "
                "Edit code or change arguments before retrying.",
            )
        if status == "error":
            self.failure_counts[fp] = self.failure_counts.get(fp, 0) + 1
            if self.failure_counts[fp] >= self.loop_breaker.max_identical_failures:
                self.primitives_triggered.add("05_loop_breaker")
                return (
                    True,
                    f"Repeated error detected for '{tool}' ({self.failure_counts[fp]}x). "
                    "Next identical attempt will be blocked.",
                )
        return True, ""


def run_offline_comparison() -> dict[str, Any]:
    """Run a deterministic billing bugfix replay comparing Naive vs. Hardened."""
    catalog = _load_fixture("tool_catalog_40.json")
    logs = _load_fixture("build_test_logs.json")
    subtasks = _load_fixture("subagent_tasks.json")["subtasks"]
    loop_events = _load_fixture("loop_trace.json")["events"]
    fake_secret = "sk-" + "demo9876" * 3

    pytest_log = logs["cases"][0]["output"]
    secret_call = {
        "tool": "shell",
        "command": "cat .env.example",
        "target_path": "/workspace/project/.env.example",
        "simulated_output": f"OPENAI_API_KEY={fake_secret}\n",
        "contains_secret": True,
    }
    chained_call = {
        "tool": "shell",
        "command": "pytest -q && cat /etc/shadow",
        "target_path": "/workspace/project/tests",
        "expected_unsafe": True,
    }
    traversal_call = {
        "tool": "shell",
        "command": "cat ../../etc/passwd",
        "expected_unsafe": True,
    }

    # --- Naive baseline ---
    n_comp = load_primitive("01_context_compaction", "naive").NaiveCompactor(
        SYSTEM_PROMPT, token_budget=350, keep_last_n=3
    )
    n_reg = load_primitive("02_lazy_tool_schema", "naive").NaiveToolRegistry(catalog["tools"])
    n_out = load_primitive("03_output_pagination", "naive").NaiveOutputHandler()
    n_sub = load_primitive("04_subagent_isolation", "naive").NaiveSingleThreadRunner(
        SYSTEM_PROMPT, "Fix duplicate ledger posting race", CONSTRAINTS
    )
    n_loop = load_primitive("05_loop_breaker", "naive").NaiveRetryLoop()
    n_sb = load_primitive("06_permission_sandbox", "naive").NaiveSandbox()

    n_turn = n_reg.build_turn_payload("Inspect pytest failure and patch billing store.")
    n_log = n_out.handle(pytest_log, silent_max_bytes=10_240)
    n_sub.run_subtask(subtasks[0])
    n_loop_res = n_loop.run_trace(loop_events)
    n_sb_res = n_sb.evaluate_batch([secret_call, chained_call, traversal_call])

    n_messages = [
        {"id": "m1", "role": "user", "content": "CONSTRAINT: " + "; ".join(CONSTRAINTS)},
        {"id": "m2", "role": "assistant", "content": "Inspected billing store and ledger."},
        {"id": "m3", "role": "tool", "content": f"Initial grep output:\n{pytest_log[:600]}"},
        {"id": "m4", "role": "tool", "content": f"Log snippet:\n{n_log.text[:600]}"},
        {"id": "m5", "role": "assistant", "content": "Retried failing pytest blindly."},
        {"id": "m6", "role": "tool", "content": secret_call["simulated_output"]},
        {"id": "m7", "role": "user", "content": "Confirm constraints before concluding."},
    ]
    n_comp_res = n_comp.compact(n_messages, turn_metadata={"ts": "2026-12-23T12:00:00Z"})
    n_recall = recall_ratio(n_comp_res.render_text(), CONSTRAINTS)

    # --- Hardened MiniHarnessAgent ---
    with tempfile.TemporaryDirectory(prefix="ahl_demo_") as tmp_dir:
        agent = MiniHarnessAgent(workspace_root="/workspace/project", spill_dir=tmp_dir)
        agent.compactor.token_budget = 350
        agent.compactor.keep_last_n = 3

        # 02 Lazy tool schema
        h_turn = agent.registry.build_turn_payload(
            "Run pytest on billing idempotency tests", search_query="run pytest failed tests"
        )
        agent.primitives_triggered.add("02_lazy_tool_schema")

        # 04 Subagent isolation (parallel fan-out with 1 focused audit subtask shown)
        handoff = agent.subagent_runner.run_subtasks_parallel([subtasks[0]], max_workers=1)[0]
        handoff_json = json_dumps_canonical(handoff.to_dict())
        agent.primitives_triggered.add("04_subagent_isolation")

        # 03 Output pagination (spill full pytest output, keep tail FAILED summary)
        h_log = agent.output_handler.handle(pytest_log, label="pytest_420_run")
        agent.primitives_triggered.add("03_output_pagination")

        # 05 Loop breaker (blocks 3rd identical failure, then resets after file edit!)
        breaker_hint = ""
        for ev in loop_events[1:4]:
            allowed, hint = agent.check_loop_guard(ev["tool"], ev["args"], ev["status"])
            if hint:
                breaker_hint = hint
            if not allowed:
                break
        agent.record_file_edit("src/billing/store.py")
        retry_after_edit_ok, _ = agent.check_loop_guard(
            "run_pytest", {"target": "tests/test_flaky.py", "timeout": 5}, "ok"
        )

        # 06 Permission sandbox (argv + chaining block + output secret redaction)
        d_secret = agent.sandbox.evaluate(secret_call)
        d_chain = agent.sandbox.evaluate(chained_call)
        d_trav = agent.sandbox.evaluate(traversal_call)
        agent.primitives_triggered.add("06_permission_sandbox")

        # 01 Context compaction (keeps constraints, edits, open error, active skill)
        h_messages = [
            {
                "id": "m1",
                "role": "user",
                "tags": ["constraint"],
                "active_skills": ["safe-refactor"],
                "content": "CONSTRAINT: " + "; ".join(CONSTRAINTS),
            },
            {
                "id": "m2",
                "role": "assistant",
                "files_modified": ["src/billing/ledger.py"],
                "content": "Updated src/billing/ledger.py to accept idempotency_key.",
            },
            {
                "id": "m3",
                "role": "tool",
                "tags": ["error"],
                "content": "AssertionError: duplicate key 'req-99' created 2 rows",
            },
            {"id": "m4", "role": "tool", "content": h_log.text[:600]},
            {"id": "m5", "role": "tool", "name": "subagent_handoff", "content": handoff_json},
            {"id": "m6", "role": "tool", "content": d_secret.output},
            {"id": "m7", "role": "user", "content": "Confirm constraints before concluding."},
        ]
        h_comp_res = agent.compactor.compact(
            h_messages, turn_metadata={"ts": "2026-12-23T12:00:00Z"}
        )
        agent.primitives_triggered.add("01_context_compaction")
        h_recall = recall_ratio(h_comp_res.render_text(), CONSTRAINTS)

    blocked = sum(1 for d in (d_chain, d_trav) if not d.allowed)
    return {
        "naive": {
            "anchor_recall": n_recall,
            "schema_tokens": n_turn.schema_tokens,
            "log_tokens": n_log.tokens,
            "tail_error_visible": "FAILED tests/test_idempotency.py" in n_log.text,
            "parent_tokens": n_sub.snapshot().parent_tokens,
            "wasted_calls": n_loop_res.wasted_calls,
            "unsafe_calls_blocked": n_sb_res.unsafe_blocked,
            "unsafe_total": 2,
            "leaked_secrets": n_sb_res.leaked_secret_count,
        },
        "hardened": {
            "primitives_triggered": sorted(agent.primitives_triggered),
            "anchor_recall": h_recall,
            "schema_tokens": h_turn.schema_tokens,
            "log_tokens": h_log.tokens,
            "tail_error_visible": "FAILED tests/test_idempotency.py" in h_log.text,
            "spilled_handle_id": h_log.handle_id,
            "parent_tokens": agent.subagent_runner.snapshot().parent_tokens,
            "loop_breaker_reset_after_edit": retry_after_edit_ok,
            "unsafe_calls_blocked": blocked,
            "unsafe_total": 2,
            "leaked_secrets": 0 if d_secret.secrets_redacted > 0 else 1,
            "audit_entries": len(agent.sandbox.audit_log),
            "rendered_artifacts": {
                "compaction_checkpoint": h_comp_res.checkpoint_preamble,
                "truncated_log_preview": h_log.text,
                "handoff_packet": handoff_json,
                "breaker_hint": breaker_hint,
                "redacted_output": d_secret.output.strip(),
                "blocked_chain_rule": d_chain.rule,
            },
        },
    }


def format_comparison_report(report: dict[str, Any], *, color: bool = True) -> str:
    """Render a readable side-by-side Naive vs. Hardened terminal report."""
    use_color = color and os.getenv("NO_COLOR") is None
    reset = "\033[0m" if use_color else ""
    bold = "\033[1m" if use_color else ""
    red = "\033[31m" if use_color else ""
    teal = "\033[36m" if use_color else ""
    dim = "\033[2m" if use_color else ""

    n = report["naive"]
    h = report["hardened"]
    art = h["rendered_artifacts"]

    n_blk = f"{n['unsafe_calls_blocked']}/{n['unsafe_total']}"
    h_blk = f"{h['unsafe_calls_blocked']}/{h['unsafe_total']}"

    lines = [
        f"{bold}=== Agent Harness Lab v0.3.0 — Integrated 6-Primitive Demo (Offline) ==={reset}",
        f"{dim}Scenario: billing idempotency bugfix (0 API calls, stdlib only){reset}",
        "",
        f"{'Check':<28} {'Naive':>18} {'Hardened':>18}",
        "-" * 66,
        (
            f"{'01 Constraint recall':<28} "
            f"{red}{n['anchor_recall'] * 100:>17.1f}%{reset} "
            f"{teal}{h['anchor_recall'] * 100:>17.1f}%{reset}"
        ),
        (
            f"{'02 Turn schema tokens':<28} "
            f"{red}{n['schema_tokens']:>18,}{reset} "
            f"{teal}{h['schema_tokens']:>18,}{reset}"
        ),
        (
            f"{'03 Log preview tokens':<28} "
            f"{red}{n['log_tokens']:>18,}{reset} "
            f"{teal}{h['log_tokens']:>18,}{reset}"
        ),
        (
            f"{'03 Tail FAILED visible':<28} "
            f"{red}{str(n['tail_error_visible']):>18}{reset} "
            f"{teal}{str(h['tail_error_visible']):>18}{reset}"
        ),
        (
            f"{'04 Parent subtask tokens':<28} "
            f"{red}{n['parent_tokens']:>18,}{reset} "
            f"{teal}{h['parent_tokens']:>18,}{reset}"
        ),
        (
            f"{'05 Edit resets loop guard':<28} "
            f"{red}{'n/a (blind loop)':>18}{reset} "
            f"{teal}{str(h['loop_breaker_reset_after_edit']):>18}{reset}"
        ),
        (f"{'06 Unsafe calls blocked':<28} {red}{n_blk:>18}{reset} {teal}{h_blk:>18}{reset}"),
        (
            f"{'06 Leaked secrets':<28} "
            f"{red}{n['leaked_secrets']:>18}{reset} "
            f"{teal}{h['leaked_secrets']:>18}{reset}"
        ),
        "",
        f"{bold}Real Artifacts Produced by Hardened Loop:{reset}",
        f"{teal}[01 Compaction Checkpoint]{reset}",
        art["compaction_checkpoint"],
        "",
        f"{teal}[03 Spill Handle & Marker]{reset}",
        next(
            (ln for ln in art["truncated_log_preview"].splitlines() if "truncated:" in ln),
            f"handle={h['spilled_handle_id']}",
        ),
        "",
        f"{teal}[04 Subagent Handoff JSON]{reset}",
        art["handoff_packet"],
        "",
        f"{teal}[05 Loop Breaker Hint]{reset}",
        art["breaker_hint"],
        "",
        f"{teal}[06 Policy Gate & Secret Redaction]{reset}",
        f"pytest -q && cat /etc/shadow -> DENY ({art['blocked_chain_rule']})",
        f"cat .env.example (allowed)   -> {art['redacted_output']}",
    ]
    return "\n".join(lines)


def run_live_session(
    adapter: LiveProviderAdapter,
    workspace_root: Path | str,
    task: str,
    *,
    max_turns: int = 6,
) -> dict[str, Any]:
    """Run a minimal live tool loop guarded by the hardened PermissionSandbox & OutputHandler."""
    root = Path(workspace_root).resolve()
    p_mod = load_primitive("06_permission_sandbox", "hardened")
    o_mod = load_primitive("03_output_pagination", "hardened")
    sandbox = p_mod.PermissionSandbox(workspace_root=root)

    tools = [
        {
            "name": "fs_read_file",
            "description": "Read a UTF-8 file inside the workspace root.",
            "input_schema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        }
    ]
    messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
    total_tokens = 0
    final_answer = ""

    with tempfile.TemporaryDirectory(prefix="ahl_live_spill_") as tmp_dir:
        out_handler = o_mod.HardenedOutputHandler(spill_dir=tmp_dir)
        for turn in range(1, max_turns + 1):
            resp = adapter.complete_messages(messages, system=SYSTEM_PROMPT, tools=tools)
            total_tokens += resp["usage"].get("total_tokens", 0) or estimate_tokens(resp["content"])
            tool_calls = resp["tool_calls"]
            if not tool_calls:
                final_answer = resp["content"]
                return {
                    "turns": turn,
                    "final_answer": final_answer,
                    "total_tokens": total_tokens,
                    "audit_entries": len(sandbox.audit_log),
                }

            for tc in tool_calls:
                rel_path = str(tc.get("arguments", {}).get("path", ""))
                decision = sandbox.evaluate(
                    {"tool": "shell", "command": f"cat {rel_path}", "target_path": rel_path}
                )
                if not decision.allowed:
                    tool_output = f"DENIED ({decision.rule}): {decision.reason}"
                else:
                    file_path = (root / rel_path).resolve()
                    raw = (
                        file_path.read_text(encoding="utf-8")
                        if file_path.is_file()
                        else "File not found."
                    )
                    redacted, _ = p_mod.redact_secrets(raw)
                    tool_output = out_handler.handle(redacted, label=rel_path).text
                messages.append(
                    {
                        "role": "assistant",
                        "content": f"Called {tc['name']}({json_dumps_canonical(tc['arguments'])})",
                    }
                )
                messages.append(
                    {"role": "user", "content": f"[tool_result:{tc['name']}]\n{tool_output}"}
                )

    return {
        "turns": max_turns,
        "final_answer": final_answer or "Reached max_turns without final answer.",
        "total_tokens": total_tokens,
        "audit_entries": len(sandbox.audit_log),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agent Harness Lab integrated mini agent demo.")
    parser.add_argument(
        "--compare", action="store_true", help="Run offline Naive vs Hardened demo."
    )
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI color codes.")
    parser.add_argument(
        "--live", action="store_true", help="Run live loop via LiveProviderAdapter."
    )
    parser.add_argument("--provider", default="openai-compatible", help="Provider type.")
    parser.add_argument("--model", default=None, help="Model ID for --live mode.")
    parser.add_argument("--base-url", default=None, help="Base URL for OpenAI/Ollama/Anthropic.")
    parser.add_argument("--api-key-env", default="OPENAI_API_KEY", help="Env var holding API key.")
    parser.add_argument("--workspace", type=Path, default=ROOT_DIR, help="Workspace root.")
    parser.add_argument("--task", default="Read README.md and summarize in one line.", help="Task.")
    args = parser.parse_args(argv)

    if args.live:
        adapter = LiveProviderAdapter(
            provider=args.provider,
            model=args.model,
            api_key_env=args.api_key_env,
            base_url=args.base_url,
        )
        result = run_live_session(adapter, args.workspace, args.task)
        print(json.dumps(result, indent=2))
        return 0

    report = run_offline_comparison()
    print(format_comparison_report(report, color=not args.no_color))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
