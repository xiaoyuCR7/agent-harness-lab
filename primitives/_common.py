"""Shared deterministic utilities for token estimation and KV-cache prefix tracking."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any

# Deterministic word/code token approximation (no external tokenizer dependency).
# Splits ASCII words, digits, punctuation clusters, and non-ASCII runs separately.
_TOKEN_PATTERN = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+|[^\sA-Za-z0-9_]|[\t\n\r ]+"
)


def estimate_tokens(text: str) -> int:
    """Return a deterministic, reproducible token estimate for offline ablations.

    This approximates BPE subword density for code and JSON:
    - Short identifiers (<= 6 chars) count as 1 token; longer ones add 1 per 4 chars.
    - Punctuation and numeric clusters count individually or per 3 digits.
    - Pure whitespace runs are folded conservatively.
    """
    if not text:
        return 0
    total = 0
    for match in _TOKEN_PATTERN.finditer(text):
        piece = match.group(0)
        if piece.isspace():
            newlines = piece.count("\n")
            total += newlines if newlines > 0 else 0
        elif piece.isalpha() or "_" in piece:
            length = len(piece)
            total += 1 if length <= 6 else 1 + (length - 1) // 4
        elif piece.isdigit():
            total += max(1, (len(piece) + 2) // 3)
        else:
            total += 1
    return max(1, total)


def json_dumps_canonical(data: Any) -> str:
    """Serialize JSON deterministically with sorted keys to preserve prefix hashes."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_prefix(text: str, length: int = 16) -> str:
    """Return a short deterministic SHA-256 hex digest."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def longest_common_prefix_len(a: str, b: str) -> int:
    """Return the character length of the longest common prefix between two strings."""
    limit = min(len(a), len(b))
    idx = 0
    while idx < limit and a[idx] == b[idx]:
        idx += 1
    return idx


@dataclass
class CacheStepStats:
    """Cache reuse statistics for a single request turn."""

    turn: int
    total_tokens: int
    cached_prefix_tokens: int
    uncached_tokens: int
    prefix_invalidated: bool


@dataclass
class CachePrefixTracker:
    """Tracks KV-cache prefix reuse across consecutive serialized requests."""

    _prev_payload: str | None = field(default=None, init=False, repr=False)
    _prev_prefix_zone: str | None = field(default=None, init=False, repr=False)
    history: list[CacheStepStats] = field(default_factory=list, init=False)

    def record(self, turn: int, static_prefix: str, dynamic_suffix: str = "") -> CacheStepStats:
        """Record one request payload split into static prefix and dynamic suffix."""
        full_payload = static_prefix + dynamic_suffix
        total_tokens = estimate_tokens(full_payload)

        if self._prev_payload is None:
            cached_tokens = 0
            invalidated = False
        else:
            lcp_len = longest_common_prefix_len(self._prev_payload, full_payload)
            cached_tokens = estimate_tokens(full_payload[:lcp_len]) if lcp_len > 0 else 0
            # Prefix invalidation occurs whenever the static prefix changed from last turn.
            invalidated = self._prev_prefix_zone != static_prefix

        cached_tokens = min(cached_tokens, total_tokens)
        uncached_tokens = total_tokens - cached_tokens
        stats = CacheStepStats(
            turn=turn,
            total_tokens=total_tokens,
            cached_prefix_tokens=cached_tokens,
            uncached_tokens=uncached_tokens,
            prefix_invalidated=invalidated,
        )
        self.history.append(stats)
        self._prev_payload = full_payload
        self._prev_prefix_zone = static_prefix
        return stats

    @property
    def total_tokens(self) -> int:
        return sum(s.total_tokens for s in self.history)

    @property
    def total_cached_tokens(self) -> int:
        return sum(s.cached_prefix_tokens for s in self.history)

    @property
    def prefix_reuse_ratio(self) -> float:
        total = self.total_tokens
        if total == 0:
            return 0.0
        return round(self.total_cached_tokens / total, 4)

    @property
    def invalidations(self) -> int:
        return sum(1 for s in self.history if s.prefix_invalidated)
