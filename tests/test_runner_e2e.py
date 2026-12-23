"""End-to-end tests for eval.runner and report generation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eval.metrics import LiveProviderAdapter
from eval.runner import main, run_all


def test_runner_produces_all_reports(tmp_path: Path) -> None:
    exit_code = main(["--output-dir", str(tmp_path)])
    assert exit_code == 0

    summary_path = tmp_path / "benchmark_summary.json"
    table_path = tmp_path / "benchmark_table.md"
    chart_path = tmp_path / "ablation_chart.svg"

    assert summary_path.exists()
    assert table_path.exists()
    assert chart_path.exists()

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["mode"] == "offline_deterministic_replay"
    assert (
        summary["primitives"]["01_context_compaction"]["hardened"]["overall_anchor_recall"] == 1.0
    )
    assert (
        summary["primitives"]["02_lazy_tool_schema"]["hardened"]["cumulative_schema_tokens"]
        < summary["primitives"]["02_lazy_tool_schema"]["naive"]["cumulative_schema_tokens"]
    )
    assert (
        summary["primitives"]["03_output_pagination"]["hardened"]["total_initial_tokens"]
        < summary["primitives"]["03_output_pagination"]["naive"]["total_initial_tokens"]
    )

    svg = chart_path.read_text(encoding="utf-8")
    assert svg.startswith("<svg ")
    assert "</svg>" in svg


def test_run_all_is_deterministic_on_metrics() -> None:
    first = run_all()
    second = run_all()
    assert first["primitives"] == second["primitives"]


def test_live_adapter_raises_without_credentials() -> None:
    adapter = LiveProviderAdapter(api_key_env="DEFINITELY_UNSET_AHL_KEY", model=None)
    with pytest.raises(RuntimeError):
        adapter.complete("test")
