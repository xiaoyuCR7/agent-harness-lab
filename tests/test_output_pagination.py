"""Tests for Primitive 03: Output pagination and spill-to-disk."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from primitives import load_primitive

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "build_test_logs.json"


def test_small_output_passes_through_without_spill(tmp_path: Path) -> None:
    hard_mod = load_primitive("03_output_pagination", "hardened")
    handler = hard_mod.HardenedOutputHandler(spill_dir=tmp_path)
    res = handler.handle("ok\nall tests passed\n")
    assert res.truncated is False
    assert res.handle_id is None
    assert res.next_cursor is None


def test_large_output_spills_retains_tail_and_paginates(tmp_path: Path) -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    case = data["cases"][0]
    naive_mod = load_primitive("03_output_pagination", "naive")
    hard_mod = load_primitive("03_output_pagination", "hardened")

    naive = naive_mod.NaiveOutputHandler()
    silent = naive.handle(case["output"], silent_max_bytes=10_240)
    assert silent.truncated is True
    assert silent.truncation_disclosed is False
    assert case["tail_must_contain"] not in silent.text

    hard = hard_mod.HardenedOutputHandler(spill_dir=tmp_path)
    res = hard.handle(case["output"], label=case["name"])
    assert res.truncated is True
    assert res.truncation_disclosed is True
    assert res.handle_id is not None
    assert res.spill_path is not None and Path(res.spill_path).exists()
    assert case["tail_must_contain"] in res.text
    assert res.returned_bytes < res.total_bytes

    # Paginate forward until we find the middle needle.
    cursor = res.next_cursor
    found = False
    while cursor is not None and not found:
        page = hard.read_page(res.handle_id, cursor=cursor, limit_lines=50)
        if case["middle_needle"] in page.text:
            found = True
        cursor = page.next_cursor
    assert found is True

    with pytest.raises(KeyError):
        hard.read_page("spill_nonexistent")
