"""Shared metric helpers and optional live-provider adapter stub."""

from __future__ import annotations

import os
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
    """Optional stub for running live LLM evaluations with a user-supplied API key.

    Offline deterministic replay (`make bench`) never touches the network or
    requires credentials. To wire a live provider, subclass or replace `complete`.
    """

    provider: str = "openai-compatible"
    model: str | None = None
    api_key_env: str = "OPENAI_API_KEY"

    def is_configured(self) -> bool:
        return bool(os.getenv(self.api_key_env) and self.model)

    def complete(self, prompt: str, **kwargs: Any) -> str:
        if not self.is_configured():
            raise RuntimeError(
                f"Live mode requires environment variable {self.api_key_env} and --model. "
                "Run without --live for offline deterministic replay benchmarks."
            )
        raise NotImplementedError(
            "LiveProviderAdapter.complete() is an intentional zero-dependency stub. "
            "Plug in your preferred HTTP client or SDK when running live trials."
        )
