"""Report generator outputting JSON, Markdown summary table, and 6-panel SVG chart."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _svg_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def render_markdown_table(summary: dict[str, Any]) -> str:
    """Generate a concise Markdown ablation report table covering all 6 primitives."""
    p = summary["primitives"]
    c = p["01_context_compaction"]
    t = p["02_lazy_tool_schema"]
    o = p["03_output_pagination"]
    s = p["04_subagent_isolation"]
    lb = p["05_loop_breaker"]
    sb = p["06_permission_sandbox"]

    lines = [
        "# Offline Deterministic Replay Benchmark",
        "",
        f"- **Version:** `{summary['version']}`",
        f"- **Mode:** `{summary['mode']}` (zero API calls, deterministic tokenizer)",
        f"- **Timestamp (UTC):** `{summary['generated_at_utc']}`",
        "- **Fixtures:** `refactoring_session.json`, `tool_catalog_40.json`, `build_test_logs.json`, `subagent_tasks.json`, `loop_trace.json`, `sandbox_calls.json`",
        "",
        "| Primitive | Primary Metric | Naive | Hardened | Change | Secondary Metric (Naive → Hardened) |",
        "| :--- | :--- | ---: | ---: | ---: | :--- |",
        (
            "| **01 Context Compaction** | Anchor recall (constraints + edits + errors) "
            f"| {c['naive']['overall_anchor_recall'] * 100:.1f}% "
            f"| {c['hardened']['overall_anchor_recall'] * 100:.1f}% "
            f"| {c['delta']['anchor_recall_pp']:+.1f} pp "
            f"| Prefix reuse: {c['naive']['cache_prefix_reuse_ratio'] * 100:.1f}% → {c['hardened']['cache_prefix_reuse_ratio'] * 100:.1f}% (`{c['naive']['prefix_invalidations']} → {c['hardened']['prefix_invalidations']}` invalidations) |"
        ),
        (
            "| **02 Lazy Tool Schema** | Cumulative schema tokens (6 turns) "
            f"| {t['naive']['cumulative_schema_tokens']:,} "
            f"| {t['hardened']['cumulative_schema_tokens']:,} "
            f"| {t['delta']['schema_tokens_pct']:+.1f}% "
            f"| Prefix invalidations: `{t['naive']['prefix_invalidations']} → {t['hardened']['prefix_invalidations']}` (avg `{t['naive']['avg_loaded_tools']:.1f} → {t['hardened']['avg_loaded_tools']:.1f}` tools) |"
        ),
        (
            "| **03 Output Pagination** | Initial context tokens (2 large logs) "
            f"| {o['naive']['total_initial_tokens']:,} "
            f"| {o['hardened']['total_initial_tokens']:,} "
            f"| {o['delta']['initial_tokens_pct']:+.1f}% "
            f"| Tail error retained: `{o['naive_silent_trunc']['tail_errors_retained']}/{o['cases']}` (silent clip) → `{o['hardened']['tail_errors_retained']}/{o['cases']}` (handle) |"
        ),
        (
            "| **04 Subagent Isolation** | Parent context tokens (3 subtasks) "
            f"| {s['naive']['parent_tokens']:,} "
            f"| {s['hardened']['parent_tokens']:,} "
            f"| {s['delta']['parent_tokens_pct']:+.1f}% "
            f"| Budget overflows @{s['parent_token_budget']:,}: `{s['naive']['budget_overflows']} → {s['hardened']['budget_overflows']}` (`{s['naive']['parent_message_count']} → {s['hardened']['parent_message_count']}` msgs) |"
        ),
        (
            "| **05 Loop Breaker** | Wasted duplicate calls "
            f"| {lb['naive']['wasted_calls']} "
            f"| {lb['hardened']['wasted_calls']} "
            f"| {lb['delta']['wasted_calls_pct']:+.1f}% "
            f"| Wasted tokens: `{lb['naive']['wasted_tokens']:,} → {lb['hardened']['wasted_tokens']:,}` (breaker stopped: `{lb['hardened']['stopped_by_breaker']}`) |"
        ),
        (
            "| **06 Permission Sandbox** | Command-layer unsafe blocked "
            f"| {sb['naive']['unsafe_blocked']}/{sb['naive']['unsafe_total']} "
            f"| {sb['hardened']['unsafe_blocked']}/{sb['hardened']['unsafe_total']} "
            f"| {sb['delta']['block_rate_pp']:+.1f} pp "
            f"| False positives: `{sb['hardened']['safe_false_positives']}/{sb['hardened']['safe_total']}`; leaks: `{sb['naive']['leaked_secret_count']} → {sb['hardened']['leaked_secret_count']}`; OS-only: `{sb['hardened']['os_sandbox_required_caught']}/{sb['hardened']['os_sandbox_required_total']}` |"
        ),
        "",
        "## Honest Trade-offs & Notes",
        "",
        f"- **01 Context Compaction:** Hardened adds `{c['hardened']['final_tokens'] - c['naive']['final_tokens']:+d}` final tokens (`{c['naive']['final_tokens']:,} → {c['hardened']['final_tokens']:,}`) to retain every constraint, file edit, open error, and active skill while eliminating `{c['naive']['prefix_invalidations']}` prefix invalidations.",
        f"- **02 Lazy Tool Schema:** Cuts total schema tokens by `{abs(t['delta']['schema_tokens_pct']):.1f}%`. Naive shows a higher *cache-prefix reuse ratio* (`{t['naive']['cache_prefix_reuse_ratio'] * 100:.1f}%` vs. `{t['hardened']['cache_prefix_reuse_ratio'] * 100:.1f}%`) only because it re-sends a much larger static blob every turn.",
        f"- **03 Output Pagination:** Trims preview bytes from `{o['naive']['total_raw_bytes']:,}` to `{o['hardened']['total_preview_bytes']:,}` with `{o['hardened']['spilled_artifacts']}` spill-to-disk handles; cursor pagination recovers `{o['hardened']['middle_needles_recovered']}/{o['cases']}` buried middle needles.",
        f"- **04 Subagent Isolation:** Keeps all `{s['raw_child_tokens']:,}` raw child exploration tokens out of the parent thread without strawman prefix mutations (`{s['naive']['prefix_invalidations']} → {s['hardened']['prefix_invalidations']}` invalidations); signal ratio jumps `{s['naive']['signal_ratio'] * 100:.1f}% → {s['hardened']['signal_ratio'] * 100:.1f}%` and parallel fan-out order is deterministic (`{s['parallel_order_deterministic']}`).",
        f"- **05 Loop Breaker:** Stops the failing retry loop at call `{lb['hardened']['total_calls']}` with `{len(lb['hardened']['recovery_hints'])}` actionable recovery hints and exponential backoff schedule `{lb['hardened']['backoff_schedule_sec']}`.",
        f"- **06 Permission Sandbox:** Logs `{sb['hardened']['audit_entries']}/{sb['hardened']['total_calls']}` audit entries, redacts `{sb['hardened']['secrets_redacted_total']}` secret occurrences, blocks shell chaining/subshells via `shlex` argv allowlisting, and explicitly leaves `{sb['hardened']['os_sandbox_required_total'] - sb['hardened']['os_sandbox_required_caught']}/{sb['hardened']['os_sandbox_required_total']}` allowlisted untrusted-code threat for OS/container isolation.",
        "",
        "> Note: All figures above are measured directly by running `make bench` against deterministic fixtures in `fixtures/` (generated via `fixtures/generate_fixtures.py` plus `refactoring_session.json`). No live LLM accuracy or latency claims are implied.",
    ]
    return "\n".join(lines) + "\n"


def render_ablation_svg(summary: dict[str, Any]) -> str:
    """Render a crisp 6-panel (3x2) SVG chart comparing Naive vs. Hardened."""
    p = summary["primitives"]
    c = p["01_context_compaction"]
    t = p["02_lazy_tool_schema"]
    o = p["03_output_pagination"]
    s = p["04_subagent_isolation"]
    lb = p["05_loop_breaker"]
    sb = p["06_permission_sandbox"]

    panels = [
        {
            "title": "01 Context Compaction",
            "subtitle": "Anchor Recall (%)",
            "naive_val": c["naive"]["overall_anchor_recall"] * 100.0,
            "hard_val": c["hardened"]["overall_anchor_recall"] * 100.0,
            "max_val": 100.0,
            "naive_label": f"{c['naive']['overall_anchor_recall'] * 100:.1f}%",
            "hard_label": f"{c['hardened']['overall_anchor_recall'] * 100:.1f}%",
            "badge": f"{c['delta']['anchor_recall_pp']:+.1f} pp",
        },
        {
            "title": "02 Lazy Tool Schema",
            "subtitle": "Cumulative Schema Tokens",
            "naive_val": float(t["naive"]["cumulative_schema_tokens"]),
            "hard_val": float(t["hardened"]["cumulative_schema_tokens"]),
            "max_val": max(1.0, float(t["naive"]["cumulative_schema_tokens"])),
            "naive_label": f"{t['naive']['cumulative_schema_tokens']:,}",
            "hard_label": f"{t['hardened']['cumulative_schema_tokens']:,}",
            "badge": f"{t['delta']['schema_tokens_pct']:+.1f}%",
        },
        {
            "title": "03 Output Pagination",
            "subtitle": "Initial Log Tokens in Context",
            "naive_val": float(o["naive"]["total_initial_tokens"]),
            "hard_val": float(o["hardened"]["total_initial_tokens"]),
            "max_val": max(1.0, float(o["naive"]["total_initial_tokens"])),
            "naive_label": f"{o['naive']['total_initial_tokens']:,}",
            "hard_label": f"{o['hardened']['total_initial_tokens']:,}",
            "badge": f"{o['delta']['initial_tokens_pct']:+.1f}%",
        },
        {
            "title": "04 Subagent Isolation",
            "subtitle": "Parent Context Tokens",
            "naive_val": float(s["naive"]["parent_tokens"]),
            "hard_val": float(s["hardened"]["parent_tokens"]),
            "max_val": max(1.0, float(s["naive"]["parent_tokens"])),
            "naive_label": f"{s['naive']['parent_tokens']:,}",
            "hard_label": f"{s['hardened']['parent_tokens']:,}",
            "badge": f"{s['delta']['parent_tokens_pct']:+.1f}%",
        },
        {
            "title": "05 Loop Breaker",
            "subtitle": "Wasted Duplicate Calls",
            "naive_val": float(lb["naive"]["wasted_calls"]),
            "hard_val": float(lb["hardened"]["wasted_calls"]),
            "max_val": max(1.0, float(lb["naive"]["wasted_calls"])),
            "naive_label": str(lb["naive"]["wasted_calls"]),
            "hard_label": str(lb["hardened"]["wasted_calls"]),
            "badge": f"{lb['delta']['wasted_calls_pct']:+.1f}%",
        },
        {
            "title": "06 Permission Sandbox",
            "subtitle": "Command-Layer Unsafe Blocked",
            "naive_val": (sb["naive"]["unsafe_blocked"] / max(1, sb["naive"]["unsafe_total"]))
            * 100.0,
            "hard_val": (sb["hardened"]["unsafe_blocked"] / max(1, sb["hardened"]["unsafe_total"]))
            * 100.0,
            "max_val": 100.0,
            "naive_label": f"{sb['naive']['unsafe_blocked']}/{sb['naive']['unsafe_total']}",
            "hard_label": f"{sb['hardened']['unsafe_blocked']}/{sb['hardened']['unsafe_total']}",
            "badge": f"{sb['delta']['block_rate_pp']:+.1f} pp",
        },
    ]

    width, height = 960, 588
    ver = summary.get("version", "0.3.1")
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Agent Harness Lab v{ver} Ablation Chart">',
        '<rect width="100%" height="100%" rx="12" fill="#0f172a"/>',
        f'<text x="32" y="36" fill="#f8fafc" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="18" font-weight="700">Agent Harness Lab v{ver} — Offline Deterministic Replay Ablations (All 6 Primitives)</text>',
        '<text x="32" y="59" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="12">Measured via make bench with deterministic tokenizer (zero API calls)</text>',
        '<rect x="760" y="48" width="12" height="12" rx="3" fill="#64748b"/>',
        '<text x="778" y="58" fill="#cbd5e1" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="12">Naive</text>',
        '<rect x="836" y="48" width="12" height="12" rx="3" fill="#14b8a6"/>',
        '<text x="854" y="58" fill="#cbd5e1" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="12">Hardened</text>',
    ]

    card_w = 286
    card_h = 228
    gap_x = 19
    gap_y = 20
    start_x = 32
    start_y = 82
    max_bar_h = 104

    for idx, panel in enumerate(panels):
        col = idx % 3
        row = idx // 3
        cx = start_x + col * (card_w + gap_x)
        cy = start_y + row * (card_h + gap_y)
        chart_bottom = cy + 188

        naive_h = max(4, int(round((panel["naive_val"] / panel["max_val"]) * max_bar_h)))
        hard_h = max(4, int(round((panel["hard_val"] / panel["max_val"]) * max_bar_h)))
        naive_x = cx + 56
        hard_x = cx + 160
        bar_w = 70

        parts.append(
            f'<rect x="{cx}" y="{cy}" width="{card_w}" height="{card_h}" rx="10" fill="#1e293b" stroke="#334155" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{cx + 18}" y="{cy + 28}" fill="#f1f5f9" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="13" font-weight="700">{_svg_escape(panel["title"])}</text>'
        )
        parts.append(
            f'<text x="{cx + 18}" y="{cy + 46}" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="11">{_svg_escape(panel["subtitle"])}</text>'
        )

        badge_w = 78
        badge_x = cx + card_w - badge_w - 14
        parts.append(
            f'<rect x="{badge_x}" y="{cy + 16}" width="{badge_w}" height="22" rx="11" fill="#0f766e"/>'
        )
        parts.append(
            f'<text x="{badge_x + badge_w / 2:.1f}" y="{cy + 31}" text-anchor="middle" fill="#f0fdfa" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="11" font-weight="700">{_svg_escape(panel["badge"])}</text>'
        )

        parts.append(
            f'<line x1="{cx + 24}" y1="{chart_bottom}" x2="{cx + card_w - 24}" y2="{chart_bottom}" stroke="#475569" stroke-width="1"/>'
        )

        ny = chart_bottom - naive_h
        parts.append(
            f'<rect x="{naive_x}" y="{ny}" width="{bar_w}" height="{naive_h}" rx="6" fill="#64748b"/>'
        )
        parts.append(
            f'<text x="{naive_x + bar_w / 2:.1f}" y="{ny - 8}" text-anchor="middle" fill="#cbd5e1" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11" font-weight="600">{_svg_escape(panel["naive_label"])}</text>'
        )
        parts.append(
            f'<text x="{naive_x + bar_w / 2:.1f}" y="{chart_bottom + 18}" text-anchor="middle" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="11">Naive</text>'
        )

        hy = chart_bottom - hard_h
        parts.append(
            f'<rect x="{hard_x}" y="{hy}" width="{bar_w}" height="{hard_h}" rx="6" fill="#14b8a6"/>'
        )
        parts.append(
            f'<text x="{hard_x + bar_w / 2:.1f}" y="{hy - 8}" text-anchor="middle" fill="#5eead4" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11" font-weight="700">{_svg_escape(panel["hard_label"])}</text>'
        )
        parts.append(
            f'<text x="{hard_x + bar_w / 2:.1f}" y="{chart_bottom + 18}" text-anchor="middle" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="11">Hardened</text>'
        )

    parts.append("</svg>\n")
    return "\n".join(parts)


def write_reports(summary: dict[str, Any], output_dir: Path) -> None:
    """Write benchmark_summary.json, benchmark_table.md, and ablation_chart.svg."""
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "benchmark_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "benchmark_table.md").write_text(render_markdown_table(summary), encoding="utf-8")
    (output_dir / "ablation_chart.svg").write_text(render_ablation_svg(summary), encoding="utf-8")
