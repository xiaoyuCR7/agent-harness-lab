"""Tests for the integrated 6-primitive examples/mini_harness_agent.py demo."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from eval.metrics import LiveProviderAdapter
from examples.mini_harness_agent import (
    MiniHarnessAgent,
    main,
    run_live_session,
    run_offline_comparison,
)


def test_offline_comparison_wires_all_six_primitives() -> None:
    report = run_offline_comparison()
    naive = report["naive"]
    hard = report["hardened"]

    assert set(hard["primitives_triggered"]) == {
        "01_context_compaction",
        "02_lazy_tool_schema",
        "03_output_pagination",
        "04_subagent_isolation",
        "05_loop_breaker",
        "06_permission_sandbox",
    }
    assert hard["loop_breaker_reset_after_edit"] is True
    assert hard["unsafe_calls_blocked"] >= 2
    assert hard["leaked_secrets"] == 0
    assert naive["leaked_secrets"] >= 1
    assert hard["anchor_recall"] == 1.0
    assert hard["anchor_recall"] > naive["anchor_recall"]
    assert hard["spilled_handle_id"] is not None
    assert hard["spilled_handle_id"].startswith("spill_")
    assert "<compaction_checkpoint>" in hard["rendered_artifacts"]["compaction_checkpoint"]
    assert "[REDACTED_SECRET]" in hard["rendered_artifacts"]["redacted_output"]


def test_cli_demo_no_color_prints_comparison_and_artifacts(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["--compare", "--no-color"])
    assert code == 0
    out = capsys.readouterr().out
    assert "Naive" in out
    assert "Hardened" in out
    assert "<compaction_checkpoint>" in out
    assert "spill_" in out
    assert "[REDACTED_SECRET]" in out
    assert "worktree_id" in out


def test_live_mode_against_local_http_server(tmp_path: Path) -> None:
    target = tmp_path / "hello.txt"
    target.write_text("idempotency_ok=true\n", encoding="utf-8")
    turn = {"n": 0}

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            turn["n"] += 1
            if turn["n"] == 1:
                payload = {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "c1",
                                        "type": "function",
                                        "function": {
                                            "name": "fs_read_file",
                                            "arguments": json.dumps({"path": "hello.txt"}),
                                        },
                                    }
                                ],
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
                }
            else:
                payload = {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Verified hello.txt contains idempotency_ok=true.",
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 30, "completion_tokens": 10, "total_tokens": 40},
                }
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        adapter = LiveProviderAdapter(
            provider="openai-compatible",
            model="local-test",
            api_key_env="",
            base_url=f"http://127.0.0.1:{port}/v1",
        )
        result = run_live_session(adapter, tmp_path, "Check hello.txt", max_turns=4)
        assert "idempotency_ok=true" in result["final_answer"]
        assert result["turns"] == 2
        assert result["audit_entries"] == 1
        assert result["total_tokens"] == 68
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_check_loop_guard_delegates_to_loop_breaker(tmp_path: Path) -> None:
    agent = MiniHarnessAgent(workspace_root=tmp_path, spill_dir=tmp_path)
    agent.loop_breaker.token_budget = 80

    ok1, hint1 = agent.check_loop_guard("run_pytest", {"target": "t.py"}, "error", output="boom")
    assert ok1 is True
    assert hint1 == ""
    assert agent.loop_breaker.backoff_schedule == [0.5]

    ok2, hint2 = agent.check_loop_guard("run_pytest", {"target": "t.py"}, "error", output="boom")
    assert ok2 is True
    assert "Repeated error" in hint2
    assert agent.loop_breaker.backoff_schedule == [0.5, 1.0]
    assert "05_loop_breaker" in agent.primitives_triggered

    agent.record_file_edit("src/app.py")
    # Failure counts were cleared, so a small call passes; a huge call hits retained token budget.
    ok3, _ = agent.check_loop_guard("run_pytest", {"target": "t.py"}, "ok", output="ok")
    assert ok3 is True
    ok4, hint4 = agent.check_loop_guard("run_pytest", {"target": "t.py"}, "ok", output="x" * 400)
    assert ok4 is False
    assert "token budget" in hint4


def test_live_mode_denies_empty_path_tool_call(tmp_path: Path) -> None:
    turn = {"n": 0}

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            turn["n"] += 1
            if turn["n"] == 1:
                payload = {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "c1",
                                        "type": "function",
                                        "function": {
                                            "name": "fs_read_file",
                                            "arguments": json.dumps({"path": ""}),
                                        },
                                    }
                                ],
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                }
            else:
                last_msg = body["messages"][-1]["content"]
                assert "DENIED (path_boundary_violation)" in last_msg
                payload = {
                    "choices": [{"message": {"role": "assistant", "content": "Path denied."}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15},
                }
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        adapter = LiveProviderAdapter(
            provider="openai-compatible",
            model="local-test",
            api_key_env="",
            base_url=f"http://127.0.0.1:{port}/v1",
        )
        result = run_live_session(adapter, tmp_path, "Read empty path", max_turns=3)
        assert result["final_answer"] == "Path denied."
        assert result["audit_entries"] == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
