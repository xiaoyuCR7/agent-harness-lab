"""Tests for the zero-dependency urllib LiveProviderAdapter."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from eval.metrics import LiveProviderAdapter


@contextmanager
def _local_json_server(
    handler_fn: Any,
) -> Iterator[tuple[int, list[tuple[str, dict[str, str], dict[str, Any]]]]]:
    requests_seen: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8") if length else "{}"
            body = json.loads(raw)
            headers = {k.lower(): v for k, v in self.headers.items()}
            requests_seen.append((self.path, headers, body))
            status, payload = handler_fn(self.path, headers, body)
            encoded = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield port, requests_seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_openai_compatible_chat_completion(monkeypatch: pytest.MonkeyPatch) -> None:
    def _respond(path: str, headers: dict[str, str], body: dict[str, Any]) -> tuple[int, dict]:
        assert path == "/v1/chat/completions"
        assert headers["authorization"] == "Bearer test-key-123"
        return 200, {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "pong",
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "fs_read_file",
                                    "arguments": json.dumps({"path": "README.md"}),
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
        }

    monkeypatch.setenv("TEST_AHL_OPENAI_KEY", "test-key-123")
    with _local_json_server(_respond) as (port, seen):
        adapter = LiveProviderAdapter(
            provider="openai-compatible",
            model="gpt-test",
            api_key_env="TEST_AHL_OPENAI_KEY",
            base_url=f"http://127.0.0.1:{port}/v1",
        )
        res = adapter.complete_messages(
            [{"role": "user", "content": "Ping"}],
            system="You are terse.",
        )
        assert res["content"] == "pong"
        assert res["tool_calls"] == [
            {"id": "call_1", "name": "fs_read_file", "arguments": {"path": "README.md"}}
        ]
        assert res["usage"]["total_tokens"] == 16
        assert seen[0][2]["messages"][0] == {"role": "system", "content": "You are terse."}
        assert adapter.complete("Ping") == "pong"


def test_ollama_without_api_key() -> None:
    def _respond(path: str, headers: dict[str, str], body: dict[str, Any]) -> tuple[int, dict]:
        assert path == "/v1/chat/completions"
        assert "authorization" not in headers
        return 200, {
            "choices": [{"message": {"role": "assistant", "content": "local ok"}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
        }

    with _local_json_server(_respond) as (port, _seen):
        adapter = LiveProviderAdapter(
            provider="openai-compatible",
            model="qwen3:8b",
            api_key_env="",
            base_url=f"http://127.0.0.1:{port}/v1",
        )
        assert adapter.is_configured() is True
        assert adapter.complete("hi") == "local ok"


def test_anthropic_compatible_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    def _respond(path: str, headers: dict[str, str], body: dict[str, Any]) -> tuple[int, dict]:
        assert path == "/v1/messages"
        assert headers["x-api-key"] == "ant-test-key"
        assert headers["anthropic-version"] == "2023-06-01"
        return 200, {
            "content": [
                {"type": "text", "text": "Checking file."},
                {
                    "type": "tool_use",
                    "id": "toolu_1",
                    "name": "fs_read_file",
                    "input": {"path": "src/app.py"},
                },
            ],
            "usage": {"input_tokens": 18, "output_tokens": 7},
        }

    monkeypatch.setenv("TEST_AHL_ANTHROPIC_KEY", "ant-test-key")
    with _local_json_server(_respond) as (port, seen):
        adapter = LiveProviderAdapter(
            provider="anthropic",
            model="claude-test",
            api_key_env="TEST_AHL_ANTHROPIC_KEY",
            base_url=f"http://127.0.0.1:{port}/v1",
        )
        res = adapter.complete_messages(
            [{"role": "user", "content": "Inspect app"}],
            system="Frozen prefix.",
        )
        assert res["content"] == "Checking file."
        assert res["tool_calls"] == [
            {"id": "toolu_1", "name": "fs_read_file", "arguments": {"path": "src/app.py"}}
        ]
        assert res["usage"] == {"prompt_tokens": 18, "completion_tokens": 7, "total_tokens": 25}
        assert seen[0][2]["system"] == "Frozen prefix."


def test_missing_credentials_raises_runtime_error() -> None:
    adapter = LiveProviderAdapter(api_key_env="DEFINITELY_UNSET_AHL_KEY", model="gpt-test")
    with pytest.raises(RuntimeError):
        adapter.complete("test")
