"""Hardened tool output handler with head/tail preview, spill-to-disk, and cursors.

Incorporates late-2026 harness practices:
1. Enforces explicit byte (default 10 KiB, matching OpenAI Codex CLI's default
   ceiling) and line (default 256) thresholds.
2. Preserves BOTH head (command context) and tail (failure summary/exit status).
3. Spills full unbounded output to a workspace artifact file and returns a
   handle + opaque base64 cursor so the agent can paginate on demand without
   losing a single byte.
4. Always discloses truncation explicitly with exact byte/line counts and a
   concrete next-action hint.
"""

from __future__ import annotations

import base64
import tempfile
from dataclasses import dataclass
from pathlib import Path

from primitives._common import estimate_tokens, sha256_prefix


def _encode_cursor(line_offset: int) -> str:
    raw = str(max(0, line_offset)).encode("ascii")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> int:
    padded = cursor + "=" * (-len(cursor) % 4)
    decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("ascii")
    offset = int(decoded)
    if offset < 0:
        raise ValueError("Cursor offset must be non-negative.")
    return offset


@dataclass
class OutputPage:
    """One paginated slice read from a spilled output artifact."""

    handle_id: str
    text: str
    start_line: int
    end_line: int
    total_lines: int
    next_cursor: str | None
    tokens: int


@dataclass
class HardenedOutputResult:
    """Bounded tool output preview with explicit truncation metadata and handle."""

    text: str
    total_bytes: int
    total_lines: int
    returned_bytes: int
    returned_lines: int
    omitted_lines: int
    tokens: int
    truncated: bool
    truncation_disclosed: bool
    handle_id: str | None
    spill_path: str | None
    next_cursor: str | None


class HardenedOutputHandler:
    """Enforces bounded previews, spill-to-disk storage, and cursor pagination."""

    def __init__(
        self,
        spill_dir: Path | str | None = None,
        max_bytes: int = 10_240,
        max_lines: int = 256,
        head_lines: int = 20,
        tail_lines: int = 25,
    ) -> None:
        if head_lines < 1 or tail_lines < 1:
            raise ValueError("head_lines and tail_lines must be >= 1.")
        self.spill_dir = (
            Path(spill_dir)
            if spill_dir is not None
            else Path(tempfile.mkdtemp(prefix="ahl_spill_"))
        )
        self.spill_dir.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes
        self.max_lines = max_lines
        self.head_lines = head_lines
        self.tail_lines = tail_lines
        self._handles: dict[str, Path] = {}

    def handle(self, output: str, label: str = "tool_output") -> HardenedOutputResult:
        """Return full output if within limits; otherwise spill and emit head/tail preview."""
        raw_bytes = len(output.encode("utf-8"))
        lines = output.splitlines()
        total_lines = len(lines)

        if raw_bytes <= self.max_bytes and total_lines <= self.max_lines:
            return HardenedOutputResult(
                text=output,
                total_bytes=raw_bytes,
                total_lines=total_lines,
                returned_bytes=raw_bytes,
                returned_lines=total_lines,
                omitted_lines=0,
                tokens=estimate_tokens(output),
                truncated=False,
                truncation_disclosed=False,
                handle_id=None,
                spill_path=None,
                next_cursor=None,
            )

        digest = sha256_prefix(f"{label}:{output}", length=12)
        handle_id = f"spill_{digest}"
        spill_path = self.spill_dir / f"{handle_id}.log"
        spill_path.write_text(output, encoding="utf-8")
        self._handles[handle_id] = spill_path

        head = lines[: self.head_lines]
        tail = lines[-self.tail_lines :] if total_lines > self.head_lines else []
        omitted = max(0, total_lines - len(head) - len(tail))
        next_cursor = _encode_cursor(len(head)) if omitted > 0 else None

        marker = (
            f"\n... [truncated: omitted {omitted} lines | "
            f"total {total_lines} lines, {raw_bytes} bytes | "
            f"handle={handle_id} | next_cursor={next_cursor} | "
            f"hint: call read_page(handle_id, cursor) to inspect middle lines] ...\n"
        )
        preview = "\n".join(head) + marker + "\n".join(tail)
        returned_bytes = len(preview.encode("utf-8"))
        return HardenedOutputResult(
            text=preview,
            total_bytes=raw_bytes,
            total_lines=total_lines,
            returned_bytes=returned_bytes,
            returned_lines=len(head) + len(tail),
            omitted_lines=omitted,
            tokens=estimate_tokens(preview),
            truncated=True,
            truncation_disclosed=True,
            handle_id=handle_id,
            spill_path=str(spill_path),
            next_cursor=next_cursor,
        )

    def read_page(
        self,
        handle_id: str,
        cursor: str | None = None,
        limit_lines: int = 40,
    ) -> OutputPage:
        """Read a bounded slice of lines from a spilled artifact via opaque cursor."""
        if handle_id not in self._handles:
            raise KeyError(f"Unknown spill handle: {handle_id!r}")
        if limit_lines < 1:
            raise ValueError("limit_lines must be >= 1.")

        lines = self._handles[handle_id].read_text(encoding="utf-8").splitlines()
        total_lines = len(lines)
        start = _decode_cursor(cursor) if cursor else 0
        if start >= total_lines:
            return OutputPage(
                handle_id=handle_id,
                text="",
                start_line=total_lines,
                end_line=total_lines,
                total_lines=total_lines,
                next_cursor=None,
                tokens=0,
            )

        end = min(total_lines, start + limit_lines)
        page_text = "\n".join(lines[start:end])
        next_cursor = _encode_cursor(end) if end < total_lines else None
        return OutputPage(
            handle_id=handle_id,
            text=page_text,
            start_line=start,
            end_line=end,
            total_lines=total_lines,
            next_cursor=next_cursor,
            tokens=estimate_tokens(page_text),
        )
