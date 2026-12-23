"""Shared metric helpers and zero-dependency urllib live-provider adapter."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


def recall_ratio(rendered_text: str, required_markers: list[str]) -> float:
    """Fraction of required marker substrings present in rendered text (case-insensitive)."""
    if not required_markers:
        return 1.0
    haystack = rendered_text.lower()
    hits = sum(1 for marker in required_markers if marker.lower() in haystack)
    return round(hits / len(required_markers), 4)


def pct_delta(naive_value: float, hardened_value: float) -> float:
    """Percentage change from naive baseline to hardened variant."""
    if naive_value == 0:
        return 0.0
    return round(((hardened_value - naive_value) / naive_value) * 100.0, 2)


@dataclass
class LiveProviderAdapter:
    """Zero-dependency HTTP client for OpenAI-compatible, Ollama, and Anthropic APIs.

    Offline deterministic replay (`make bench` / `make demo`) never touches the
    network or requires credentials. Pass `api_key_env=""` for local servers
    like Ollama that do not require bearer authentication.
    """

    provider: str = "openai-compatible"
    model: str | None = None
    api_key_env: str = "OPENAI_API_KEY"
    base_url: str | None = None
    timeout_sec: float = 30.0

    def is_configured(self) -> bool:
        if not self.model:
            return False
        if not self.api_key_env:
            return True
        return bool(os.getenv(self.api_key_env))

    def _resolve_endpoint(self) -> str:
        if self.provider == "anthropic":
            base = (
                self.base_url or os.getenv("ANTHROPIC_BASE_URL") or "https://api.anthropic.com/v1"
            ).rstrip("/")
            return f"{base}/messages"
        if self.provider == "openai-compatible":
            base = (
                self.base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"
            ).rstrip("/")
            return f"{base}/chat/completions"
        raise ValueError(
            f"Unsupported provider {self.provider!r}. Expected 'openai-compatible' or 'anthropic'."
        )

    def _post_json(
        self, url: str, headers: dict[str, str], payload: dict[str, Any]
    ) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw_body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"Provider HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Provider network/timeout error for {url}: {exc}") from exc
        try:
            return json.loads(raw_body)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Provider returned invalid JSON from {url}: {exc}") from exc

    def complete_messages(
        self,
        messages: list[dict[str, Any]],
        *,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 512,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """Send a chat/messages request and normalize content, tool_calls, and usage."""
        if not self.is_configured():
            key_hint = f"environment variable {self.api_key_env} and " if self.api_key_env else ""
            raise RuntimeError(
                f"Live mode requires {key_hint}--model. "
                "Run without --live for offline deterministic replay benchmarks."
            )

        url = self._resolve_endpoint()
        api_key = os.getenv(self.api_key_env, "") if self.api_key_env else ""
        headers = {"Content-Type": "application/json"}

        if self.provider == "anthropic":
            if api_key:
                headers["x-api-key"] = api_key
            headers["anthropic-version"] = "2023-06-01"
            payload: dict[str, Any] = {
                "model": self.model,
                "max_tokens": max_tokens,
                "messages": messages,
            }
            if system:
                payload["system"] = system
            if tools:
                payload["tools"] = tools
            raw = self._post_json(url, headers, payload)
            text_parts: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            for block in raw.get("content", []):
                if block.get("type") == "text":
                    text_parts.append(str(block.get("text", "")))
                elif block.get("type") == "tool_use":
                    tool_calls.append(
                        {
                            "id": str(block.get("id", "")),
                            "name": str(block.get("name", "")),
                            "arguments": block.get("input", {}),
                        }
                    )
            raw_usage = raw.get("usage", {})
            in_tok = int(raw_usage.get("input_tokens", 0))
            out_tok = int(raw_usage.get("output_tokens", 0))
            return {
                "content": "".join(text_parts),
                "tool_calls": tool_calls,
                "usage": {
                    "prompt_tokens": in_tok,
                    "completion_tokens": out_tok,
                    "total_tokens": in_tok + out_tok,
                },
            }

        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        wire_messages: list[dict[str, Any]] = []
        if system:
            wire_messages.append({"role": "system", "content": system})
        wire_messages.extend(messages)
        payload = {
            "model": self.model,
            "messages": wire_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "parameters": t.get("input_schema", {"type": "object", "properties": {}}),
                    },
                }
                for t in tools
            ]
        raw = self._post_json(url, headers, payload)
        choices = raw.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise RuntimeError(
                f"Provider returned empty or malformed choices for model {self.model!r}."
            )
        choice = choices[0].get("message") or {}
        tool_calls = []
        for tc in choice.get("tool_calls", []) or []:
            fn = tc.get("function", {})
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError as exc:
                    raise RuntimeError(
                        f"Malformed JSON arguments for tool {fn.get('name', '')!r}: {exc}"
                    ) from exc
            else:
                parsed_args = raw_args
            tool_calls.append(
                {
                    "id": str(tc.get("id", "")),
                    "name": str(fn.get("name", "")),
                    "arguments": parsed_args,
                }
            )
        raw_usage = raw.get("usage", {})
        prompt_tok = int(raw_usage.get("prompt_tokens", 0))
        comp_tok = int(raw_usage.get("completion_tokens", 0))
        total_tok = int(raw_usage.get("total_tokens", prompt_tok + comp_tok))
        return {
            "content": str(choice.get("content") or ""),
            "tool_calls": tool_calls,
            "usage": {
                "prompt_tokens": prompt_tok,
                "completion_tokens": comp_tok,
                "total_tokens": total_tok,
            },
        }

    def complete(self, prompt: str, **kwargs: Any) -> str:
        """Convenience wrapper returning just the assistant text content."""
        result = self.complete_messages([{"role": "user", "content": prompt}], **kwargs)
        return str(result["content"])
