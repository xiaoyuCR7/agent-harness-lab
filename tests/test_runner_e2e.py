"""End-to-end tests for eval.runner and report generation across all 6 primitives."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eval.metrics import LiveProviderAdapter
from eval.runner import main, run_all


def test_runner_produces_all_reports_for_six_primitives(tmp_path: Path) -> None:
    exit_code = main(["--output-dir", str(tmp_path)])
    assert exit_code == 0

    summary_path = tmp_path / "benchmark_summary.json"
    table_path = tmp_path / "benchmark_table.md"
    chart_path = tmp_path / "ablation_chart.svg"

    assert summary_path.exists()
    assert table_path.exists()
    assert chart_path.exists()

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["version"] == "0.2.0"
    assert summary["mode"] == "offline_deterministic_replay"

    prims = summary["primitives"]
    assert set(prims) == {
        "01_context_compaction",
        "02_lazy_tool_schema",
        "03_output_pagination",
        "04_subagent_isolation",
        "05_loop_breaker",
        "06_permission_sandbox",
    }
    assert prims["01_context_compaction"]["hardened"]["overall_anchor_recall"] == 1.0
    assert (
        prims["02_lazy_tool_schema"]["hardened"]["cumulative_schema_tokens"]
        < prims["02_lazy_tool_schema"]["naive"]["cumulative_schema_tokens"]
    )
    assert (
        prims["03_output_pagination"]["hardened"]["total_initial_tokens"]
        < prims["03_output_pagination"]["naive"]["total_initial_tokens"]
    )
    assert (
        prims["04_subagent_isolation"]["hardened"]["parent_tokens"]
        < prims["04_subagent_isolation"]["naive"]["parent_tokens"]
    )
    assert prims["05_loop_breaker"]["hardened"]["stopped_by_breaker"] is True
    assert (
        prims["06_permission_sandbox"]["hardened"]["unsafe_blocked"]
        == prims["06_permission_sandbox"]["hardened"]["unsafe_total"]
    )

    svg = chart_path.read_text(encoding="utf-8")
    assert svg.startswith("<svg ")
    assert "06 Permission Sandbox" in svg
    assert "</svg>" in svg


def test_run_all_is_deterministic_on_metrics() -> None:
    first = run_all()
    second = run_all()
    assert first["primitives"] == second["primitives"]


def test_live_adapter_raises_without_credentials() -> None:
    adapter = LiveProviderAdapter(api_key_env="DEFINITELY_UNSET_AHL_KEY", model=None)
    with pytest.raises(RuntimeError):
        adapter.complete("test")
