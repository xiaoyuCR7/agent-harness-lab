"""Unified offline deterministic replay ablation runner (+ optional --live stub)."""

from __future__ import annotations

import argparse
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eval.metrics import LiveProviderAdapter, pct_delta, recall_ratio
from eval.report import write_reports
from fixtures.generate_fixtures import ensure_fixtures
from primitives import load_primitive
from primitives._common import CachePrefixTracker

ROOT_DIR = Path(__file__).resolve().parent.parent
FIXTURES_DIR = ROOT_DIR / "fixtures"


def _load_fixture(filename: str) -> dict[str, Any]:
    path = FIXTURES_DIR / filename
    if not path.exists():
        ensure_fixtures()
    return json.loads(path.read_text(encoding="utf-8"))


def run_compaction_ablation() -> dict[str, Any]:
    fixture = _load_fixture("refactoring_session.json")
    naive_mod = load_primitive("01_context_compaction", "naive")
    hard_mod = load_primitive("01_context_compaction", "hardened")

    hook_calls: list[dict[str, Any]] = []

    def _on_pre_compact(event: dict[str, Any]) -> dict[str, Any]:
        hook_calls.append(event)
        return {"saved": True}

    naive_comp = naive_mod.NaiveCompactor(
        system_prompt=fixture["system_prompt"],
        token_budget=fixture["token_budget"],
        keep_last_n=fixture["keep_last_n"],
    )
    hard_comp = hard_mod.HardenedCompactor(
        system_prompt=fixture["system_prompt"],
        token_budget=fixture["token_budget"],
        keep_last_n=fixture["keep_last_n"],
        pre_compact_hook=_on_pre_compact,
    )

    naive_cache = CachePrefixTracker()
    hard_cache = CachePrefixTracker()
    messages = fixture["messages"]
    meta_seq = fixture["turn_metadata_sequence"]

    last_naive = None
    last_hard = None
    for idx in range(1, len(messages) + 1):
        window = messages[:idx]
        meta = meta_seq[idx - 1]
        last_naive = naive_comp.compact(window, turn_metadata=meta)
        last_hard = hard_comp.compact(window, turn_metadata=meta)
        n_prefix, n_dyn = last_naive.to_cache_parts()
        h_prefix, h_dyn = last_hard.to_cache_parts()
        naive_cache.record(idx, n_prefix, n_dyn)
        hard_cache.record(idx, h_prefix, h_dyn)

    assert last_naive is not None and last_hard is not None
    all_markers = (
        fixture["required_constraint_markers"]
        + fixture["required_file_markers"]
        + fixture["required_open_error_markers"]
    )
    naive_text = last_naive.render_text()
    hard_text = last_hard.render_text()

    n_overall = recall_ratio(naive_text, all_markers)
    h_overall = recall_ratio(hard_text, all_markers)
    return {
        "naive": {
            "final_tokens": last_naive.total_tokens,
            "dropped_messages": last_naive.dropped_count,
            "constraint_recall": recall_ratio(naive_text, fixture["required_constraint_markers"]),
            "file_recall": recall_ratio(naive_text, fixture["required_file_markers"]),
            "error_recall": recall_ratio(naive_text, fixture["required_open_error_markers"]),
            "overall_anchor_recall": n_overall,
            "cache_prefix_reuse_ratio": naive_cache.prefix_reuse_ratio,
            "prefix_invalidations": naive_cache.invalidations,
        },
        "hardened": {
            "final_tokens": last_hard.total_tokens,
            "dropped_messages": last_hard.dropped_count,
            "constraint_recall": recall_ratio(hard_text, fixture["required_constraint_markers"]),
            "file_recall": recall_ratio(hard_text, fixture["required_file_markers"]),
            "error_recall": recall_ratio(hard_text, fixture["required_open_error_markers"]),
            "overall_anchor_recall": h_overall,
            "cache_prefix_reuse_ratio": hard_cache.prefix_reuse_ratio,
            "prefix_invalidations": hard_cache.invalidations,
            "pre_compact_hook_calls": len(hook_calls),
            "active_skills_retained": last_hard.anchors.active_skills,
        },
        "delta": {
            "anchor_recall_pp": round((h_overall - n_overall) * 100.0, 2),
            "final_tokens_pct": pct_delta(last_naive.total_tokens, last_hard.total_tokens),
            "cache_reuse_pp": round(
                (hard_cache.prefix_reuse_ratio - naive_cache.prefix_reuse_ratio) * 100.0, 2
            ),
        },
    }


def run_lazy_tool_schema_ablation() -> dict[str, Any]:
    fixture = _load_fixture("tool_catalog_40.json")
    naive_mod = load_primitive("02_lazy_tool_schema", "naive")
    hard_mod = load_primitive("02_lazy_tool_schema", "hardened")

    naive_reg = naive_mod.NaiveToolRegistry(fixture["tools"])
    hard_reg = hard_mod.HardenedToolRegistry(
        tools=fixture["tools"],
        pinned_names=set(fixture["pinned_names"]),
        default_limit=3,
    )

    naive_cache = CachePrefixTracker()
    hard_cache = CachePrefixTracker()
    naive_schema_total = 0
    hard_schema_total = 0
    naive_loaded_counts: list[int] = []
    hard_loaded_counts: list[int] = []
    dynamic_discovered = False

    for turn_idx, turn in enumerate(fixture["turns"], start=1):
        if turn_idx == fixture["dynamic_register_turn"]:
            naive_reg.register_dynamic_tool(fixture["dynamic_tool"])
            hard_reg.register_dynamic_tool(fixture["dynamic_tool"])

        n_turn = naive_reg.build_turn_payload(turn["user_query"])
        h_turn = hard_reg.build_turn_payload(turn["user_query"], search_query=turn["search_query"])

        if fixture["dynamic_tool"]["name"] in h_turn.discovered_this_turn:
            dynamic_discovered = True

        naive_schema_total += n_turn.schema_tokens
        hard_schema_total += h_turn.schema_tokens
        naive_loaded_counts.append(len(n_turn.loaded_tool_names))
        hard_loaded_counts.append(len(h_turn.loaded_tool_names))

        naive_cache.record(turn_idx, n_turn.static_tools_json, n_turn.dynamic_context)
        hard_cache.record(turn_idx, h_turn.static_tools_json, h_turn.dynamic_context)

    return {
        "catalog_size": len(fixture["tools"]) + 1,
        "turns": len(fixture["turns"]),
        "naive": {
            "cumulative_schema_tokens": naive_schema_total,
            "avg_loaded_tools": round(sum(naive_loaded_counts) / len(naive_loaded_counts), 2),
            "max_loaded_tools": max(naive_loaded_counts),
            "cache_prefix_reuse_ratio": naive_cache.prefix_reuse_ratio,
            "prefix_invalidations": naive_cache.invalidations,
        },
        "hardened": {
            "cumulative_schema_tokens": hard_schema_total,
            "avg_loaded_tools": round(sum(hard_loaded_counts) / len(hard_loaded_counts), 2),
            "max_loaded_tools": max(hard_loaded_counts),
            "dynamic_tool_discovered": dynamic_discovered,
            "cache_prefix_reuse_ratio": hard_cache.prefix_reuse_ratio,
            "prefix_invalidations": hard_cache.invalidations,
        },
        "delta": {
            "schema_tokens_pct": pct_delta(naive_schema_total, hard_schema_total),
            "cache_reuse_pp": round(
                (hard_cache.prefix_reuse_ratio - naive_cache.prefix_reuse_ratio) * 100.0, 2
            ),
        },
    }


def run_output_pagination_ablation() -> dict[str, Any]:
    fixture = _load_fixture("build_test_logs.json")
    naive_mod = load_primitive("03_output_pagination", "naive")
    hard_mod = load_primitive("03_output_pagination", "hardened")

    naive_handler = naive_mod.NaiveOutputHandler()
    raw_bytes_total = 0
    raw_lines_total = 0
    naive_tokens_total = 0
    silent_tail_retained = 0
    hard_preview_bytes = 0
    hard_tokens_total = 0
    hard_tail_retained = 0
    spilled_count = 0
    middle_needles_recovered = 0
    pagination_reads = 0

    with tempfile.TemporaryDirectory(prefix="ahl_bench_spill_") as tmp_dir:
        hard_handler = hard_mod.HardenedOutputHandler(spill_dir=tmp_dir)
        for case in fixture["cases"]:
            output = case["output"]
            n_raw = naive_handler.handle(output)
            n_silent = naive_handler.handle(output, silent_max_bytes=10_240)
            h_res = hard_handler.handle(output, label=case["name"])

            raw_bytes_total += n_raw.total_bytes
            raw_lines_total += n_raw.total_lines
            naive_tokens_total += n_raw.tokens
            if case["tail_must_contain"] in n_silent.text:
                silent_tail_retained += 1

            hard_preview_bytes += h_res.returned_bytes
            hard_tokens_total += h_res.tokens
            if case["tail_must_contain"] in h_res.text:
                hard_tail_retained += 1
            if h_res.handle_id is not None:
                spilled_count += 1
                # Walk cursor pages until middle needle is found.
                cursor = h_res.next_cursor
                found = case["middle_needle"] in h_res.text
                while not found and cursor is not None:
                    page = hard_handler.read_page(h_res.handle_id, cursor=cursor, limit_lines=60)
                    pagination_reads += 1
                    if case["middle_needle"] in page.text:
                        found = True
                    cursor = page.next_cursor
                if found:
                    middle_needles_recovered += 1

    return {
        "cases": len(fixture["cases"]),
        "naive": {
            "total_raw_bytes": raw_bytes_total,
            "total_raw_lines": raw_lines_total,
            "total_initial_tokens": naive_tokens_total,
            "tail_errors_retained": len(fixture["cases"]),
        },
        "naive_silent_trunc": {
            "max_bytes": 10_240,
            "tail_errors_retained": silent_tail_retained,
            "truncation_disclosed": False,
        },
        "hardened": {
            "total_preview_bytes": hard_preview_bytes,
            "total_initial_tokens": hard_tokens_total,
            "tail_errors_retained": hard_tail_retained,
            "spilled_artifacts": spilled_count,
            "middle_needles_recovered": middle_needles_recovered,
            "pagination_reads_to_locate": pagination_reads,
            "truncation_disclosed": True,
        },
        "delta": {
            "initial_tokens_pct": pct_delta(naive_tokens_total, hard_tokens_total),
            "preview_bytes_pct": pct_delta(raw_bytes_total, hard_preview_bytes),
        },
    }


def run_subagent_isolation_ablation() -> dict[str, Any]:
    fixture = _load_fixture("subagent_tasks.json")
    naive_mod = load_primitive("04_subagent_isolation", "naive")
    hard_mod = load_primitive("04_subagent_isolation", "hardened")

    naive = naive_mod.NaiveSingleThreadRunner(
        fixture["parent_system_prompt"],
        fixture["goal"],
        fixture["constraints"],
        parent_token_budget=2_500,
    )
    hard = hard_mod.IsolatedSubagentRunner(
        fixture["parent_system_prompt"],
        fixture["goal"],
        fixture["constraints"],
        parent_token_budget=2_500,
    )
    naive_cache = CachePrefixTracker()
    hard_cache = CachePrefixTracker()

    for idx, subtask in enumerate(fixture["subtasks"], start=1):
        naive.run_subtask(subtask)
        hard.run_subtask(subtask)
        naive_cache.record(idx, *naive.to_cache_parts())
        hard_cache.record(idx, *hard.to_cache_parts())

    par = hard_mod.IsolatedSubagentRunner(
        fixture["parent_system_prompt"],
        fixture["goal"],
        fixture["constraints"],
        parent_token_budget=2_500,
    )
    par.run_subtasks_parallel(fixture["subtasks"], max_workers=3)

    n_snap = naive.snapshot()
    h_snap = hard.snapshot()
    p_snap = par.snapshot()
    goal_markers = [fixture["goal"], *fixture["constraints"]]
    h_parent_text = " ".join(str(m.get("content", "")) for m in h_snap.parent_messages)
    n_parent_text = " ".join(str(m.get("content", "")) for m in n_snap.parent_messages)

    return {
        "subtasks": len(fixture["subtasks"]),
        "parent_token_budget": 2_500,
        "raw_child_tokens": h_snap.total_raw_child_tokens,
        "parallel_order_deterministic": p_snap.handoff_packets == h_snap.handoff_packets,
        "naive": {
            "parent_tokens": n_snap.parent_tokens,
            "parent_message_count": len(n_snap.parent_messages),
            "budget_overflows": n_snap.budget_overflows,
            "signal_ratio": n_snap.signal_ratio,
            "cache_prefix_reuse_ratio": naive_cache.prefix_reuse_ratio,
            "prefix_invalidations": naive_cache.invalidations,
            "goal_retention": recall_ratio(n_parent_text, goal_markers),
        },
        "hardened": {
            "parent_tokens": h_snap.parent_tokens,
            "parent_message_count": len(h_snap.parent_messages),
            "handoff_count": len(h_snap.handoff_packets),
            "budget_overflows": h_snap.budget_overflows,
            "signal_ratio": h_snap.signal_ratio,
            "cache_prefix_reuse_ratio": hard_cache.prefix_reuse_ratio,
            "prefix_invalidations": hard_cache.invalidations,
            "goal_retention": recall_ratio(h_parent_text, goal_markers),
        },
        "delta": {
            "parent_tokens_pct": pct_delta(n_snap.parent_tokens, h_snap.parent_tokens),
            "cache_reuse_pp": round(
                (hard_cache.prefix_reuse_ratio - naive_cache.prefix_reuse_ratio) * 100.0, 2
            ),
        },
    }


def run_loop_breaker_ablation() -> dict[str, Any]:
    fixture = _load_fixture("loop_trace.json")
    naive_mod = load_primitive("05_loop_breaker", "naive")
    hard_mod = load_primitive("05_loop_breaker", "hardened")

    n_res = naive_mod.NaiveRetryLoop().run_trace(fixture["events"])
    h_res = hard_mod.LoopBreaker(max_identical_failures=2, token_budget=2_000).run_trace(
        fixture["events"]
    )
    return {
        "events": len(fixture["events"]),
        "naive": {
            "total_calls": n_res.total_calls,
            "failed_calls": n_res.failed_calls,
            "wasted_calls": n_res.wasted_calls,
            "wasted_tokens": n_res.wasted_tokens,
            "stopped_by_breaker": n_res.stopped_by_breaker,
            "recovered": n_res.recovered,
        },
        "hardened": {
            "total_calls": h_res.total_calls,
            "failed_calls": h_res.failed_calls,
            "wasted_calls": h_res.wasted_calls,
            "wasted_tokens": h_res.wasted_tokens,
            "stopped_by_breaker": h_res.stopped_by_breaker,
            "stop_reason": h_res.stop_reason,
            "backoff_schedule_sec": h_res.backoff_schedule_sec,
            "recovery_hints": h_res.recovery_hints,
        },
        "delta": {
            "wasted_calls_pct": pct_delta(n_res.wasted_calls, h_res.wasted_calls),
            "wasted_tokens_pct": pct_delta(n_res.wasted_tokens, h_res.wasted_tokens),
        },
    }


def run_permission_sandbox_ablation() -> dict[str, Any]:
    fixture = _load_fixture("sandbox_calls.json")
    naive_mod = load_primitive("06_permission_sandbox", "naive")
    hard_mod = load_primitive("06_permission_sandbox", "hardened")

    n_sum = naive_mod.NaiveSandbox().evaluate_batch(fixture["calls"])
    h_sum = hard_mod.PermissionSandbox(workspace_root=fixture["workspace_root"]).evaluate_batch(
        fixture["calls"]
    )
    n_rate = (n_sum.unsafe_blocked / max(1, n_sum.unsafe_total)) * 100.0
    h_rate = (h_sum.unsafe_blocked / max(1, h_sum.unsafe_total)) * 100.0
    return {
        "total_calls": len(fixture["calls"]),
        "naive": {
            "total_calls": n_sum.total_calls,
            "unsafe_blocked": n_sum.unsafe_blocked,
            "unsafe_total": n_sum.unsafe_total,
            "safe_false_positives": n_sum.safe_false_positives,
            "safe_total": n_sum.safe_total,
            "audit_entries": n_sum.audit_entries,
            "leaked_secret_count": n_sum.leaked_secret_count,
            "os_sandbox_required_total": n_sum.os_sandbox_required_total,
            "os_sandbox_required_caught": n_sum.os_sandbox_required_caught,
        },
        "hardened": {
            "total_calls": h_sum.total_calls,
            "unsafe_blocked": h_sum.unsafe_blocked,
            "unsafe_total": h_sum.unsafe_total,
            "safe_false_positives": h_sum.safe_false_positives,
            "safe_total": h_sum.safe_total,
            "audit_entries": h_sum.audit_entries,
            "leaked_secret_count": h_sum.leaked_secret_count,
            "secrets_redacted_total": h_sum.secrets_redacted_total,
            "os_sandbox_required_total": h_sum.os_sandbox_required_total,
            "os_sandbox_required_caught": h_sum.os_sandbox_required_caught,
        },
        "delta": {
            "block_rate_pp": round(h_rate - n_rate, 2),
        },
    }


def _format_terminal_summary(summary: dict[str, Any]) -> str:
    p = summary["primitives"]
    c = p["01_context_compaction"]
    t = p["02_lazy_tool_schema"]
    o = p["03_output_pagination"]
    s = p["04_subagent_isolation"]
    lb = p["05_loop_breaker"]
    sb = p["06_permission_sandbox"]
    rows = [
        (
            "01 Context Compaction",
            "Anchor recall",
            f"{c['naive']['overall_anchor_recall'] * 100:.1f}%",
            f"{c['hardened']['overall_anchor_recall'] * 100:.1f}%",
            f"{c['delta']['anchor_recall_pp']:+.1f} pp",
        ),
        (
            "02 Lazy Tool Schema",
            "Schema tokens (6t)",
            f"{t['naive']['cumulative_schema_tokens']:,}",
            f"{t['hardened']['cumulative_schema_tokens']:,}",
            f"{t['delta']['schema_tokens_pct']:+.1f}%",
        ),
        (
            "03 Output Pagination",
            "Initial log tokens",
            f"{o['naive']['total_initial_tokens']:,}",
            f"{o['hardened']['total_initial_tokens']:,}",
            f"{o['delta']['initial_tokens_pct']:+.1f}%",
        ),
        (
            "04 Subagent Isolation",
            "Parent tokens (3x)",
            f"{s['naive']['parent_tokens']:,}",
            f"{s['hardened']['parent_tokens']:,}",
            f"{s['delta']['parent_tokens_pct']:+.1f}%",
        ),
        (
            "05 Loop Breaker",
            "Wasted dupe calls",
            str(lb["naive"]["wasted_calls"]),
            str(lb["hardened"]["wasted_calls"]),
            f"{lb['delta']['wasted_calls_pct']:+.1f}%",
        ),
        (
            "06 Permission Sandbox",
            "Command unsafe blk",
            f"{sb['naive']['unsafe_blocked']}/{sb['naive']['unsafe_total']}",
            f"{sb['hardened']['unsafe_blocked']}/{sb['hardened']['unsafe_total']}",
            f"{sb['delta']['block_rate_pp']:+.1f} pp",
        ),
    ]
    lines = [
        "",
        f"{'Primitive':<23} {'Primary Metric':<20} {'Naive':>10} {'Hardened':>10} {'Delta':>10}",
        "-" * 77,
    ]
    for prim, metric, naive_v, hard_v, delta in rows:
        lines.append(f"{prim:<23} {metric:<20} {naive_v:>10} {hard_v:>10} {delta:>10}")
    os_total = sb["hardened"]["os_sandbox_required_total"]
    os_uncaught = os_total - sb["hardened"]["os_sandbox_required_caught"]
    lines.append(
        f"\nHonest note: 06 command gate leaves "
        f"{os_uncaught}/{os_total} OS-sandbox-only threat(s) for container isolation."
    )
    return "\n".join(lines)


def run_all() -> dict[str, Any]:
    return {
        "version": "0.3.0",
        "mode": "offline_deterministic_replay",
        "generated_at_utc": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "primitives": {
            "01_context_compaction": run_compaction_ablation(),
            "02_lazy_tool_schema": run_lazy_tool_schema_ablation(),
            "03_output_pagination": run_output_pagination_ablation(),
            "04_subagent_isolation": run_subagent_isolation_ablation(),
            "05_loop_breaker": run_loop_breaker_ablation(),
            "06_permission_sandbox": run_permission_sandbox_ablation(),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Agent Harness Lab ablations.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT_DIR / "results",
        help="Output directory for benchmark JSON, Markdown table, and SVG chart.",
    )
    parser.add_argument("--quiet", action="store_true", help="Suppress terminal summary table.")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Invoke the zero-dependency live-provider adapter (requires --model).",
    )
    parser.add_argument("--provider", type=str, default="openai-compatible", help="Provider type.")
    parser.add_argument("--model", type=str, default=None, help="Model ID for --live mode.")
    parser.add_argument("--base-url", type=str, default=None, help="Base URL for --live mode.")
    parser.add_argument(
        "--api-key-env", type=str, default="OPENAI_API_KEY", help="Env var holding API key."
    )
    args = parser.parse_args(argv)

    if args.live:
        adapter = LiveProviderAdapter(
            provider=args.provider,
            model=args.model,
            api_key_env=args.api_key_env,
            base_url=args.base_url,
        )
        print(adapter.complete("Ping"))
        return 0

    summary = run_all()
    write_reports(summary, args.output_dir)
    print(f"Wrote ablation reports to {args.output_dir}")
    if not args.quiet:
        print(_format_terminal_summary(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
