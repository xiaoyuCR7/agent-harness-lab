"""End-to-end tests for eval.runner and report generation across all 6 primitives."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eval.metrics import LiveProviderAdapter
from eval.runner import FIXTURES_DIR, main, run_all, run_loop_breaker_ablation
from primitives import load_primitive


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
    assert summary["version"] == "0.3.0"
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


def test_ensure_fixtures_generates_missing_file() -> None:
    target = FIXTURES_DIR / "loop_trace.json"
    if target.exists():
        target.unlink()
    result = run_loop_breaker_ablation()
    assert target.exists()
    assert result["hardened"]["stopped_by_breaker"] is True


def test_primitive_readme_constructor_signatures(tmp_path: Path) -> None:
    c_mod = load_primitive("01_context_compaction", "hardened")
    c_mod.HardenedCompactor(system_prompt="...", token_budget=950, keep_last_n=6)

    t_mod = load_primitive("02_lazy_tool_schema", "hardened")
    t_mod.HardenedToolRegistry(tools=[], pinned_names={"fs_read_file"}, default_limit=3)

    o_mod = load_primitive("03_output_pagination", "hardened")
    o_mod.HardenedOutputHandler(spill_dir=tmp_path)

    s_mod = load_primitive("04_subagent_isolation", "hardened")
    s_mod.IsolatedSubagentRunner(
        parent_system_prompt="...",
        goal="Audit auth and DB layers",
        constraints=["No breaking API changes"],
    )

    l_mod = load_primitive("05_loop_breaker", "hardened")
    l_mod.LoopBreaker(max_identical_failures=2, token_budget=2000)

    p_mod = load_primitive("06_permission_sandbox", "hardened")
    p_mod.PermissionSandbox(workspace_root=tmp_path)
