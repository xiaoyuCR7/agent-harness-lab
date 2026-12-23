"""Report generator outputting JSON, Markdown summary table, and SVG chart."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _svg_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def render_markdown_table(summary: dict[str, Any]) -> str:
    """Generate a concise Markdown ablation report table from measured results."""
    c = summary["primitives"]["01_context_compaction"]
    t = summary["primitives"]["02_lazy_tool_schema"]
    o = summary["primitives"]["03_output_pagination"]

    lines = [
        "# Offline Deterministic Replay Benchmark",
        "",
        f"- **Mode:** `{summary['mode']}` (zero API calls, deterministic tokenizer)",
        f"- **Timestamp (UTC):** `{summary['generated_at_utc']}`",
        "- **Fixtures:** `refactoring_session.json`, `tool_catalog_40.json`, `build_test_logs.json`",
        "",
        "| Primitive | Primary Metric | Naive | Hardened | Change | Secondary Metric (Naive → Hardened) |",
        "| :--- | :--- | ---: | ---: | ---: | :--- |",
        (
            "| **01 Context Compaction** | Anchor recall (constraints + edits + errors) "
            f"| {c['naive']['overall_anchor_recall'] * 100:.1f}% "
            f"| {c['hardened']['overall_anchor_recall'] * 100:.1f}% "
            f"| {c['delta']['anchor_recall_pp']:+.1f} pp "
            f"| Cache-prefix reuse: {c['naive']['cache_prefix_reuse_ratio'] * 100:.1f}% → {c['hardened']['cache_prefix_reuse_ratio'] * 100:.1f}% |"
        ),
        (
            "| **02 Lazy Tool Schema** | Cumulative schema tokens (6 turns) "
            f"| {t['naive']['cumulative_schema_tokens']:,} "
            f"| {t['hardened']['cumulative_schema_tokens']:,} "
            f"| {t['delta']['schema_tokens_pct']:+.1f}% "
            f"| Prefix invalidations: {t['naive']['prefix_invalidations']} → {t['hardened']['prefix_invalidations']} |"
        ),
        (
            "| **03 Output Pagination** | Initial context tokens (2 large logs) "
            f"| {o['naive']['total_initial_tokens']:,} "
            f"| {o['hardened']['total_initial_tokens']:,} "
            f"| {o['delta']['initial_tokens_pct']:+.1f}% "
            f"| Tail error retained: {o['naive_silent_trunc']['tail_errors_retained']}/{o['cases']} (silent clip) → {o['hardened']['tail_errors_retained']}/{o['cases']} (with handle) |"
        ),
        "",
        "## Detailed Breakdown",
        "",
        f"- **01 Context Compaction:** Naive tokens = `{c['naive']['final_tokens']:,}` (constraints `{c['naive']['constraint_recall'] * 100:.0f}%`, files `{c['naive']['file_recall'] * 100:.0f}%`, open errors `{c['naive']['error_recall'] * 100:.0f}%`, invalidations `{c['naive']['prefix_invalidations']}`); "
        f"Hardened tokens = `{c['hardened']['final_tokens']:,}` (constraints `{c['hardened']['constraint_recall'] * 100:.0f}%`, files `{c['hardened']['file_recall'] * 100:.0f}%`, open errors `{c['hardened']['error_recall'] * 100:.0f}%`, invalidations `{c['hardened']['prefix_invalidations']}`, `PreCompact` hook fired `{c['hardened']['pre_compact_hook_calls']}x`).",
        f"- **02 Lazy Tool Schema:** 40-tool catalog + 1 mid-session dynamic tool (`sec_scan_secrets`). Naive loaded `{t['naive']['max_loaded_tools']}` tools every turn; Hardened loaded `{t['hardened']['avg_loaded_tools']:.1f}` avg tools/turn (cache-prefix reuse `{t['naive']['cache_prefix_reuse_ratio'] * 100:.1f}%` → `{t['hardened']['cache_prefix_reuse_ratio'] * 100:.1f}%`).",
        f"- **03 Output Pagination:** Raw logs totaled `{o['naive']['total_raw_bytes']:,}` bytes (`{o['naive']['total_raw_lines']:,}` lines). Hardened emitted `{o['hardened']['total_preview_bytes']:,}` preview bytes with `{o['hardened']['spilled_artifacts']}` spill-to-disk handles; paginated cursor read located `{o['hardened']['middle_needles_recovered']}/{o['cases']}` buried middle needles.",
        "",
        "> Note: All numbers above are measured directly by running `make bench` against checked-in deterministic fixtures. No live LLM accuracy or latency claims are implied.",
    ]
    return "\n".join(lines) + "\n"


def render_ablation_svg(summary: dict[str, Any]) -> str:
    """Render a clean, self-contained SVG chart comparing Naive vs. Hardened."""
    c = summary["primitives"]["01_context_compaction"]
    t = summary["primitives"]["02_lazy_tool_schema"]
    o = summary["primitives"]["03_output_pagination"]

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
            "badge_color": "#0f766e",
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
            "badge_color": "#0f766e",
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
            "badge_color": "#0f766e",
        },
    ]

    width, height = 960, 340
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Agent Harness Lab Ablation Chart">',
        '<rect width="100%" height="100%" rx="12" fill="#0f172a"/>',
        '<text x="32" y="38" fill="#f8fafc" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="18" font-weight="700">Agent Harness Lab v0.1.0 — Offline Deterministic Replay Ablations</text>',
        '<text x="32" y="59" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="12">Measured via make bench with deterministic tokenizer (zero API calls)</text>',
        # Legend
        '<rect x="740" y="25" width="12" height="12" rx="3" fill="#64748b"/>',
        '<text x="758" y="35" fill="#cbd5e1" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="12">Naive</text>',
        '<rect x="815" y="25" width="12" height="12" rx="3" fill="#14b8a6"/>',
        '<text x="833" y="35" fill="#cbd5e1" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="12">Hardened</text>',
    ]

    card_w = 286
    card_h = 228
    gap = 19
    start_x = 32
    card_y = 82
    chart_bottom = card_y + 188
    max_bar_h = 104

    for idx, p in enumerate(panels):
        cx = start_x + idx * (card_w + gap)
        naive_h = max(4, int(round((p["naive_val"] / p["max_val"]) * max_bar_h)))
        hard_h = max(4, int(round((p["hard_val"] / p["max_val"]) * max_bar_h)))

        naive_x = cx + 56
        hard_x = cx + 160
        bar_w = 70

        parts.append(
            f'<rect x="{cx}" y="{card_y}" width="{card_w}" height="{card_h}" rx="10" fill="#1e293b" stroke="#334155" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{cx + 18}" y="{card_y + 28}" fill="#f1f5f9" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="14" font-weight="700">{_svg_escape(p["title"])}</text>'
        )
        parts.append(
            f'<text x="{cx + 18}" y="{card_y + 46}" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="11">{_svg_escape(p["subtitle"])}</text>'
        )

        # Delta badge
        badge_w = 72
        badge_x = cx + card_w - badge_w - 16
        parts.append(
            f'<rect x="{badge_x}" y="{card_y + 16}" width="{badge_w}" height="22" rx="11" fill="{p["badge_color"]}"/>'
        )
        parts.append(
            f'<text x="{badge_x + badge_w / 2:.1f}" y="{card_y + 31}" text-anchor="middle" fill="#f0fdfa" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="11" font-weight="700">{_svg_escape(p["badge"])}</text>'
        )

        # Baseline axis
        parts.append(
            f'<line x1="{cx + 24}" y1="{chart_bottom}" x2="{cx + card_w - 24}" y2="{chart_bottom}" stroke="#475569" stroke-width="1"/>'
        )

        # Naive bar
        ny = chart_bottom - naive_h
        parts.append(
            f'<rect x="{naive_x}" y="{ny}" width="{bar_w}" height="{naive_h}" rx="6" fill="#64748b"/>'
        )
        parts.append(
            f'<text x="{naive_x + bar_w / 2:.1f}" y="{ny - 8}" text-anchor="middle" fill="#cbd5e1" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11" font-weight="600">{_svg_escape(p["naive_label"])}</text>'
        )
        parts.append(
            f'<text x="{naive_x + bar_w / 2:.1f}" y="{chart_bottom + 18}" text-anchor="middle" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="11">Naive</text>'
        )

        # Hardened bar
        hy = chart_bottom - hard_h
        parts.append(
            f'<rect x="{hard_x}" y="{hy}" width="{bar_w}" height="{hard_h}" rx="6" fill="#14b8a6"/>'
        )
        parts.append(
            f'<text x="{hard_x + bar_w / 2:.1f}" y="{hy - 8}" text-anchor="middle" fill="#5eead4" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11" font-weight="700">{_svg_escape(p["hard_label"])}</text>'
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
