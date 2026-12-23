"""Naive unbounded tool output handler baseline.

Dumps raw stdout/stderr directly into the model context window. Also provides a
silent character-clipping variant illustrating how naive truncation drops tail
error summaries without telling the model that data was cut.
"""

from __future__ import annotations

from dataclasses import dataclass

from primitives._common import estimate_tokens


@dataclass
class NaiveOutputResult:
    """Unbounded raw tool output returned directly to the model."""

    text: str
    total_bytes: int
    total_lines: int
    returned_bytes: int
    returned_lines: int
    tokens: int
    truncated: bool
    truncation_disclosed: bool
    handle_id: str | None = None


class NaiveOutputHandler:
    """Returns full raw tool output verbatim with no spill-to-disk or pagination."""

    def handle(self, output: str, silent_max_bytes: int | None = None) -> NaiveOutputResult:
        raw_bytes = len(output.encode("utf-8"))
        lines = output.splitlines()
        total_lines = len(lines)

        if silent_max_bytes is not None and raw_bytes > silent_max_bytes:
            clipped = output.encode("utf-8")[:silent_max_bytes].decode("utf-8", errors="ignore")
            clipped_lines = clipped.splitlines()
            return NaiveOutputResult(
                text=clipped,
                total_bytes=raw_bytes,
                total_lines=total_lines,
                returned_bytes=len(clipped.encode("utf-8")),
                returned_lines=len(clipped_lines),
                tokens=estimate_tokens(clipped),
                truncated=True,
                truncation_disclosed=False,
            )

        return NaiveOutputResult(
            text=output,
            total_bytes=raw_bytes,
            total_lines=total_lines,
            returned_bytes=raw_bytes,
            returned_lines=total_lines,
            tokens=estimate_tokens(output),
            truncated=False,
            truncation_disclosed=False,
        )
