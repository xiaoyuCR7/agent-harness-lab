"""Generate visual assets for Agent Harness Lab v0.3.0.

Outputs:
- assets/harness_architecture.svg  (1080x620 panoramic 3-loop architecture)
- assets/demo_comparison.gif       (960x540 ~15s split-screen terminal GIF)
- assets/social_preview.png        (1280x640 GitHub Social Preview OG image)

Uses stdlib for SVG and Pillow (optional dev/asset tool) for PNG/GIF.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

ASSETS_DIR = ROOT_DIR / "assets"
SUMMARY_PATH = ROOT_DIR / "results" / "benchmark_summary.json"

FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def _load_summary() -> dict[str, Any]:
    return json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))


def build_architecture_svg(summary: dict[str, Any]) -> str:
    p = summary["primitives"]
    s01 = f"+{p['01_context_compaction']['delta']['anchor_recall_pp']:.0f} pp recall"
    s02 = f"{p['02_lazy_tool_schema']['delta']['schema_tokens_pct']:.1f}% schema"
    s03 = f"{p['03_output_pagination']['delta']['initial_tokens_pct']:.1f}% log tok"
    s04 = f"{p['04_subagent_isolation']['delta']['parent_tokens_pct']:.1f}% parent"
    s05 = f"{p['05_loop_breaker']['delta']['wasted_calls_pct']:.1f}% retries"
    s06 = (
        f"{p['06_permission_sandbox']['hardened']['unsafe_blocked']}/"
        f"{p['06_permission_sandbox']['hardened']['unsafe_total']} cmd blk"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="620" viewBox="0 0 1080 620" role="img" aria-label="Agent Harness Lab Panoramic Three-Loop Architecture">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#5eead4"/>
    </marker>
    <marker id="arrow-muted" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b"/>
    </marker>
  </defs>

  <!-- Canvas -->
  <rect width="1080" height="620" rx="14" fill="#0b1120" stroke="#334155" stroke-width="1.5"/>

  <!-- Header -->
  <text x="36" y="42" fill="#f8fafc" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="20" font-weight="700">Agent Harness Architecture — The Three Nested Loops (v0.3.0)</text>
  <text x="36" y="64" fill="#94a3b8" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="12">Agency comes from the model; reliability, cost, and safety come from deterministic primitives 01–06.</text>

  <!-- META LOOP -->
  <rect x="36" y="88" width="1008" height="496" rx="12" fill="#0f172a" stroke="#475569" stroke-width="1.5" stroke-dasharray="6 4"/>
  <rect x="52" y="76" width="290" height="24" rx="12" fill="#1e293b" stroke="#475569" stroke-width="1"/>
  <text x="197" y="92" text-anchor="middle" fill="#cbd5e1" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="700">META LOOP  ·  EVALUATION &amp; OPS</text>

  <!-- Meta bottom strip -->
  <rect x="64" y="516" width="952" height="50" rx="8" fill="#111c33" stroke="#334155" stroke-width="1"/>
  <text x="84" y="538" fill="#5eead4" font-family="ui-monospace, SFMono-Regular, monospace" font-size="12" font-weight="700">eval/runner.py + CI Gate</text>
  <text x="84" y="555" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11">Offline deterministic replay cassettes  -&gt;  JSON / Markdown / SVG diff  -&gt;  Live evals (LiveProviderAdapter)</text>
  <rect x="826" y="528" width="170" height="26" rx="13" fill="#0f766e"/>
  <text x="911" y="545" text-anchor="middle" fill="#f0fdfa" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11" font-weight="700">make bench · make demo</text>

  <!-- OUTER LOOP -->
  <rect x="64" y="118" width="952" height="380" rx="10" fill="#131c31" stroke="#0d9488" stroke-width="1.5"/>
  <rect x="80" y="106" width="320" height="24" rx="12" fill="#0f2930" stroke="#0d9488" stroke-width="1"/>
  <text x="240" y="122" text-anchor="middle" fill="#5eead4" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="700">OUTER LOOP  ·  SESSION &amp; ORCHESTRATION</text>

  <!-- Outer top 3 primitive cards: 01, 04, 05 -->
  <rect x="92" y="144" width="284" height="82" rx="8" fill="#1e293b" stroke="#334155" stroke-width="1"/>
  <rect x="106" y="156" width="32" height="20" rx="4" fill="#14b8a6"/>
  <text x="122" y="170" text-anchor="middle" fill="#042f2e" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11" font-weight="700">01</text>
  <text x="148" y="170" fill="#f1f5f9" font-family="ui-sans-serif, system-ui, sans-serif" font-size="13" font-weight="700">Context Compaction</text>
  <text x="106" y="192" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11">Frozen prefix + PreCompact hook</text>
  <text x="106" y="211" fill="#5eead4" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11">{s01} · &lt;compaction_checkpoint&gt;</text>

  <rect x="398" y="144" width="284" height="82" rx="8" fill="#1e293b" stroke="#334155" stroke-width="1"/>
  <rect x="412" y="156" width="32" height="20" rx="4" fill="#14b8a6"/>
  <text x="428" y="170" text-anchor="middle" fill="#042f2e" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11" font-weight="700">04</text>
  <text x="454" y="170" fill="#f1f5f9" font-family="ui-sans-serif, system-ui, sans-serif" font-size="13" font-weight="700">Subagent Isolation</text>
  <text x="412" y="192" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11">Parallel child stacks + git worktree</text>
  <text x="412" y="211" fill="#5eead4" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11">{s04} · bounded handoff JSON</text>

  <rect x="704" y="144" width="284" height="82" rx="8" fill="#1e293b" stroke="#334155" stroke-width="1"/>
  <rect x="718" y="156" width="32" height="20" rx="4" fill="#14b8a6"/>
  <text x="734" y="170" text-anchor="middle" fill="#042f2e" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11" font-weight="700">05</text>
  <text x="760" y="170" fill="#f1f5f9" font-family="ui-sans-serif, system-ui, sans-serif" font-size="13" font-weight="700">Loop Breaker &amp; Budgets</text>
  <text x="718" y="192" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11">Canonical hash + reset on edit</text>
  <text x="718" y="211" fill="#5eead4" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11">{s05} · backoff + stop_reason</text>

  <!-- Vertical connectors Outer -> Inner -->
  <line x1="234" y1="226" x2="234" y2="258" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow-muted)"/>
  <line x1="540" y1="226" x2="540" y2="258" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow-muted)"/>
  <line x1="846" y1="226" x2="846" y2="258" stroke="#64748b" stroke-width="1.5" marker-end="url(#arrow-muted)"/>

  <!-- INNER LOOP -->
  <rect x="92" y="264" width="896" height="212" rx="10" fill="#162035" stroke="#38bdf8" stroke-width="1.5"/>
  <rect x="108" y="252" width="290" height="24" rx="12" fill="#0c263b" stroke="#38bdf8" stroke-width="1"/>
  <text x="253" y="268" text-anchor="middle" fill="#7dd3fc" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="700">INNER LOOP  ·  SINGLE TURN EXECUTION</text>

  <!-- Inner pipeline boxes -->
  <!-- Step 1: 02 Lazy Tool Schema -->
  <rect x="116" y="302" width="166" height="106" rx="8" fill="#1e293b" stroke="#334155" stroke-width="1"/>
  <rect x="128" y="314" width="28" height="18" rx="4" fill="#38bdf8"/>
  <text x="142" y="327" text-anchor="middle" fill="#082f49" font-family="ui-monospace, SFMono-Regular, monospace" font-size="10" font-weight="700">02</text>
  <text x="128" y="350" fill="#f1f5f9" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12" font-weight="700">Lazy Tool Schema</text>
  <text x="128" y="368" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">Frozen tool_search</text>
  <text x="128" y="382" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">+ BM25/regex defer</text>
  <text x="128" y="398" fill="#7dd3fc" font-family="ui-monospace, SFMono-Regular, monospace" font-size="10">{s02}</text>

  <line x1="282" y1="355" x2="306" y2="355" stroke="#5eead4" stroke-width="1.8" marker-end="url(#arrow)"/>

  <!-- Step 2: LLM -->
  <rect x="312" y="312" width="112" height="86" rx="10" fill="#172554" stroke="#60a5fa" stroke-width="1.5"/>
  <text x="368" y="346" text-anchor="middle" fill="#dbeafe" font-family="ui-sans-serif, system-ui, sans-serif" font-size="14" font-weight="700">MODEL</text>
  <text x="368" y="364" text-anchor="middle" fill="#93c5fd" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">Plan / Reason</text>
  <text x="368" y="380" text-anchor="middle" fill="#93c5fd" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">Emit Tool Call</text>

  <line x1="424" y1="355" x2="448" y2="355" stroke="#5eead4" stroke-width="1.8" marker-end="url(#arrow)"/>

  <!-- Step 3: 06 PreToolUse -->
  <rect x="454" y="302" width="154" height="106" rx="8" fill="#1e293b" stroke="#f59e0b" stroke-width="1.2"/>
  <rect x="466" y="314" width="28" height="18" rx="4" fill="#f59e0b"/>
  <text x="480" y="327" text-anchor="middle" fill="#451a03" font-family="ui-monospace, SFMono-Regular, monospace" font-size="10" font-weight="700">06</text>
  <text x="466" y="350" fill="#f1f5f9" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12" font-weight="700">PreToolUse Gate</text>
  <text x="466" y="368" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">shlex argv + path</text>
  <text x="466" y="382" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">allow / ask / deny</text>
  <text x="466" y="398" fill="#fcd34d" font-family="ui-monospace, SFMono-Regular, monospace" font-size="10">{s06}</text>

  <line x1="608" y1="355" x2="632" y2="355" stroke="#5eead4" stroke-width="1.8" marker-end="url(#arrow)"/>

  <!-- Step 4: OS Sandbox / Tool -->
  <rect x="638" y="312" width="122" height="86" rx="8" fill="#1e293b" stroke="#64748b" stroke-width="1.2" stroke-dasharray="4 3"/>
  <text x="699" y="346" text-anchor="middle" fill="#e2e8f0" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12" font-weight="700">Tool Exec</text>
  <text x="699" y="364" text-anchor="middle" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">Docker / bwrap</text>
  <text x="699" y="380" text-anchor="middle" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">OS isolation</text>

  <line x1="760" y1="355" x2="784" y2="355" stroke="#5eead4" stroke-width="1.8" marker-end="url(#arrow)"/>

  <!-- Step 5: 03 + 06 PostToolUse -->
  <rect x="790" y="302" width="174" height="106" rx="8" fill="#1e293b" stroke="#334155" stroke-width="1"/>
  <rect x="802" y="314" width="28" height="18" rx="4" fill="#14b8a6"/>
  <text x="816" y="327" text-anchor="middle" fill="#042f2e" font-family="ui-monospace, SFMono-Regular, monospace" font-size="10" font-weight="700">03</text>
  <rect x="836" y="314" width="28" height="18" rx="4" fill="#f59e0b"/>
  <text x="850" y="327" text-anchor="middle" fill="#451a03" font-family="ui-monospace, SFMono-Regular, monospace" font-size="10" font-weight="700">06</text>
  <text x="802" y="350" fill="#f1f5f9" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12" font-weight="700">PostToolUse Filter</text>
  <text x="802" y="368" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">Redact + Audit Log</text>
  <text x="802" y="382" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="10">Spill + head/tail</text>
  <text x="802" y="398" fill="#5eead4" font-family="ui-monospace, SFMono-Regular, monospace" font-size="10">{s03}</text>

  <!-- Return arrow back to model / context -->
  <path d="M 877 408 L 877 444 L 368 444 L 368 404" fill="none" stroke="#5eead4" stroke-width="1.5" marker-end="url(#arrow)"/>
  <rect x="526" y="432" width="236" height="22" rx="11" fill="#0f2930" stroke="#0d9488" stroke-width="1"/>
  <text x="644" y="447" text-anchor="middle" fill="#99f6e4" font-family="ui-monospace, SFMono-Regular, monospace" font-size="10">Bounded preview + handle + [REDACTED]</text>

  <!-- Footer bar outside meta -->
  <text x="36" y="606" fill="#64748b" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11">github.com/xiaoyuCR7/agent-harness-lab  ·  Zero-framework Python 3.11+  ·  Measured offline deterministic replay</text>
  <text x="1044" y="606" text-anchor="end" fill="#64748b" font-family="ui-monospace, SFMono-Regular, monospace" font-size="11">MIT License</text>
</svg>
"""


def _render_social_preview(summary: dict[str, Any], out_path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    w, h = 1280, 640
    img = Image.new("RGB", (w, h), "#0b1120")
    draw = ImageDraw.Draw(img)

    # Subtle dot grid background
    for gx in range(32, w, 32):
        for gy in range(32, h, 32):
            draw.point((gx, gy), fill="#1e293b")

    # Outer accent border + top teal bar
    draw.rounded_rectangle([20, 20, w - 20, h - 20], radius=18, outline="#334155", width=2)
    draw.rectangle([20, 20, w - 20, 28], fill="#14b8a6")

    f_pill = ImageFont.truetype(FONT_MONO_BOLD, 16)
    f_title = ImageFont.truetype(FONT_SANS_BOLD, 62)
    f_sub = ImageFont.truetype(FONT_SANS, 25)
    f_num = ImageFont.truetype(FONT_MONO_BOLD, 18)
    f_card = ImageFont.truetype(FONT_SANS_BOLD, 20)
    f_stat = ImageFont.truetype(FONT_MONO_BOLD, 19)
    f_desc = ImageFont.truetype(FONT_SANS, 14)
    f_foot = ImageFont.truetype(FONT_MONO, 17)

    # Top pill
    draw.rounded_rectangle([68, 58, 560, 94], radius=18, fill="#0f2930", outline="#14b8a6", width=1)
    draw.text((88, 66), "ZERO-FRAMEWORK PYTHON 3.11+  ·  EN / ZH-CN", font=f_pill, fill="#5eead4")

    # Headline & tagline
    draw.text((68, 114), "Agent Harness Lab", font=f_title, fill="#f8fafc")
    draw.text(
        (68, 194),
        "The model is the driver. The harness is the vehicle.",
        font=f_sub,
        fill="#cbd5e1",
    )

    # 3x2 primitive metric cards (live values from benchmark_summary.json)
    p = summary["primitives"]
    cards = [
        (
            "01",
            "Context Compaction",
            f"+{p['01_context_compaction']['delta']['anchor_recall_pp']:.0f} pp recall",
            "10% -> 100% anchors · 0 invalid.",
        ),
        (
            "02",
            "Lazy Tool Schema",
            f"{p['02_lazy_tool_schema']['delta']['schema_tokens_pct']:.1f}% tokens",
            "61.2K -> 16.8K · frozen prefix",
        ),
        (
            "03",
            "Output Pagination",
            f"{p['03_output_pagination']['delta']['initial_tokens_pct']:.1f}% log tok",
            "Spill handles + tail retained",
        ),
        (
            "04",
            "Subagent Isolation",
            f"{p['04_subagent_isolation']['delta']['parent_tokens_pct']:.1f}% parent",
            "Parallel fan-out · 0 overflows",
        ),
        (
            "05",
            "Loop Breaker",
            f"{p['05_loop_breaker']['delta']['wasted_calls_pct']:.1f}% retries",
            "Hash + backoff + reset-on-edit",
        ),
        (
            "06",
            "Permission Sandbox",
            f"{p['06_permission_sandbox']['hardened']['unsafe_blocked']}/{p['06_permission_sandbox']['hardened']['unsafe_total']} blocked",
            "shlex argv + redact · OS note",
        ),
    ]

    card_w, card_h = 368, 130
    gap_x, gap_y = 20, 18
    start_x, start_y = 68, 258
    for idx, (num, title, stat, desc) in enumerate(cards):
        col = idx % 3
        row = idx // 3
        cx = start_x + col * (card_w + gap_x)
        cy = start_y + row * (card_h + gap_y)
        draw.rounded_rectangle(
            [cx, cy, cx + card_w, cy + card_h],
            radius=12,
            fill="#111c33",
            outline="#334155",
            width=1,
        )
        draw.rounded_rectangle([cx + 18, cy + 18, cx + 62, cy + 44], radius=6, fill="#14b8a6")
        draw.text((cx + 29, cy + 20), num, font=f_num, fill="#042f2e")
        draw.text((cx + 76, cy + 20), title, font=f_card, fill="#f1f5f9")
        draw.text((cx + 18, cy + 62), stat, font=f_stat, fill="#5eead4")
        draw.text((cx + 18, cy + 94), desc, font=f_desc, fill="#94a3b8")

    # Bottom footer
    draw.line([68, 566, w - 68, 566], fill="#334155", width=1)
    draw.text(
        (68, 582),
        "github.com/xiaoyuCR7/agent-harness-lab",
        font=f_foot,
        fill="#94a3b8",
    )
    draw.text(
        (w - 492, 582),
        "7-Ch Tutorial · make demo · v0.3.0 · MIT",
        font=f_foot,
        fill="#5eead4",
    )

    img.save(out_path, format="PNG", optimize=True)


def _render_demo_gif(summary: dict[str, Any], out_path: Path, sample_frame_path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    p = summary["primitives"]
    c = p["01_context_compaction"]
    t = p["02_lazy_tool_schema"]
    o = p["03_output_pagination"]
    s = p["04_subagent_isolation"]
    lb = p["05_loop_breaker"]
    sb = p["06_permission_sandbox"]

    w, h = 960, 540
    f_bar = ImageFont.truetype(FONT_MONO_BOLD, 13)
    f_head = ImageFont.truetype(FONT_MONO_BOLD, 14)
    f_body = ImageFont.truetype(FONT_MONO, 13)
    f_bold = ImageFont.truetype(FONT_MONO_BOLD, 13)
    f_foot = ImageFont.truetype(FONT_MONO_BOLD, 12)

    naive_steps = [
        (
            "02 Tool Schema (6 turns)",
            f"  41 tools eager -> {t['naive']['cumulative_schema_tokens']:,} tok",
            "  dynamic add -> cache invalidated (1x)",
        ),
        (
            "03 Build / Pytest Logs",
            f"  raw dump -> {o['naive']['total_initial_tokens']:,} tok in context",
            "  silent 10KB clip -> 0/2 tail FAILED kept",
        ),
        (
            "04 Single-Thread Subtasks",
            f"  3 scans inline -> {s['naive']['parent_tokens']:,} tok (40 msgs)",
            f"  budget @2.5k overflows: {s['naive']['budget_overflows']}x",
        ),
        (
            "05 Retry Loop",
            f"  reordered JSON keys -> {lb['naive']['wasted_calls']} wasted calls",
            "  stopped_by_breaker = False",
        ),
        (
            "01 Compaction & 06 Safety",
            f"  tail truncation -> {c['naive']['overall_anchor_recall'] * 100:.1f}% anchor recall",
            f"  {sb['naive']['unsafe_blocked']}/{sb['naive']['unsafe_total']} blocked · secret leaked!",
        ),
    ]

    hard_steps = [
        (
            "02 Deferred tool_search",
            f"  frozen prefix -> {t['hardened']['cumulative_schema_tokens']:,} tok ({t['delta']['schema_tokens_pct']:.1f}%)",
            "  append-only -> 0 cache invalidations",
        ),
        (
            "03 Spill + Cursor Handle",
            f"  head/tail -> {o['hardened']['total_initial_tokens']:,} tok ({o['delta']['initial_tokens_pct']:.1f}%)",
            "  spill_<hash>.log · 2/2 tail FAILED kept",
        ),
        (
            "04 Isolated Parallel Stacks",
            f"  3 handoffs -> {s['hardened']['parent_tokens']:,} tok (4 msgs)",
            f"  budget @2.5k overflows: {s['hardened']['budget_overflows']}x · 64.6% sig",
        ),
        (
            "05 LoopBreaker + Reset",
            f"  canonical hash -> {lb['hardened']['wasted_calls']} wasted call ({lb['delta']['wasted_calls_pct']:.1f}%)",
            "  circuit_open + edit resets failure count",
        ),
        (
            "01 Checkpoint & 06 Gate",
            f"  <compaction_checkpoint> -> {c['hardened']['overall_anchor_recall'] * 100:.1f}% recall",
            f"  {sb['hardened']['unsafe_blocked']}/{sb['hardened']['unsafe_total']} cmd blk · [REDACTED_SECRET]",
        ),
    ]

    frames = []
    durations = []

    def draw_frame(revealed: int, show_footer: bool) -> Image.Image:
        img = Image.new("RGB", (w, h), "#0b1120")
        d = ImageDraw.Draw(img)

        # Window frame
        d.rounded_rectangle([14, 14, w - 14, h - 14], radius=12, fill="#0f172a", outline="#334155")
        d.rounded_rectangle([14, 14, w - 14, 48], radius=12, fill="#1e293b")
        d.rectangle([14, 36, w - 14, 48], fill="#1e293b")
        # Traffic lights
        for ox, col in [(34, "#ef4444"), (54, "#f59e0b"), (74, "#22c55e")]:
            d.ellipse([ox - 6, 25, ox + 6, 37], fill=col)
        d.text(
            (100, 23),
            "agent-harness-lab  $ make demo   (offline replay, $0 API cost, stdlib only)",
            font=f_bar,
            fill="#cbd5e1",
        )

        # Left panel (Naive) & Right panel (Hardened)
        d.rounded_rectangle([28, 62, 472, 466], radius=10, fill="#1a1118", outline="#7f1d1d")
        d.rounded_rectangle([488, 62, 932, 466], radius=10, fill="#0d1f24", outline="#0f766e")

        d.rounded_rectangle([42, 74, 210, 100], radius=6, fill="#991b1b")
        d.text((54, 79), "NAIVE HARNESS", font=f_head, fill="#fef2f2")
        d.rounded_rectangle([502, 74, 696, 100], radius=6, fill="#0f766e")
        d.text((514, 79), "HARDENED HARNESS", font=f_head, fill="#f0fdfa")

        y_base = 114
        step_h = 68
        for i in range(revealed):
            nt, nl1, nl2 = naive_steps[i]
            ht, hl1, hl2 = hard_steps[i]
            y = y_base + i * step_h
            # Naive step
            d.text((44, y), f"[x] {nt}", font=f_bold, fill="#fca5a5")
            d.text((44, y + 20), nl1, font=f_body, fill="#e2e8f0")
            d.text((44, y + 38), nl2, font=f_body, fill="#fda4af")
            if i < revealed - 1:
                d.line([44, y + 59, 456, y + 59], fill="#3f1d24", width=1)
            # Hardened step
            d.text((504, y), f"[+] {ht}", font=f_bold, fill="#5eead4")
            d.text((504, y + 20), hl1, font=f_body, fill="#e2e8f0")
            d.text((504, y + 38), hl2, font=f_body, fill="#99f6e4")
            if i < revealed - 1:
                d.line([504, y + 59, 916, y + 59], fill="#134e4a", width=1)

        # Blinking waiting cursor when still stepping
        if revealed < 5:
            cy = y_base + revealed * step_h + 4
            d.rectangle([44, cy, 54, cy + 16], fill="#f87171")
            d.rectangle([504, cy, 514, cy + 16], fill="#2dd4bf")

        # Bottom summary banner
        d.rounded_rectangle([28, 478, 932, 514], radius=8, fill="#111c33", outline="#334155")
        if show_footer:
            d.text(
                (44, 489),
                "v0.3.0  ·  OS-only caught 0/1 (honest limit)  ·  Run locally: git clone && make demo",
                font=f_foot,
                fill="#5eead4",
            )
        else:
            d.text(
                (44, 489),
                f"Replaying step {min(revealed + 1, 5)}/5  ·  Zero API keys  ·  Deterministic Python 3.11+ ...",
                font=f_foot,
                fill="#94a3b8",
            )
        return img

    # Frame timeline: ~14.5s total loop
    frames.append(draw_frame(0, False))
    durations.append(900)
    for k in range(1, 6):
        frames.append(draw_frame(k, False))
        durations.append(1800)
    final_frame = draw_frame(5, True)
    frames.append(final_frame)
    durations.append(4500)

    final_frame.save(sample_frame_path, format="PNG")
    # Convert smoothly to adaptive palette GIF
    p_frames = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=128) for f in frames]
    p_frames[0].save(
        out_path,
        save_all=True,
        append_images=p_frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    summary = _load_summary()

    svg_path = ASSETS_DIR / "harness_architecture.svg"
    svg_path.write_text(build_architecture_svg(summary), encoding="utf-8")

    png_path = ASSETS_DIR / "social_preview.png"
    _render_social_preview(summary, png_path)

    gif_path = ASSETS_DIR / "demo_comparison.gif"
    sample_path = Path("/tmp/demo_frame_check.png")
    _render_demo_gif(summary, gif_path, sample_path)

    print(
        f"Generated assets:\n"
        f"  {svg_path} ({svg_path.stat().st_size:,} bytes)\n"
        f"  {png_path} ({png_path.stat().st_size:,} bytes)\n"
        f"  {gif_path} ({gif_path.stat().st_size:,} bytes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
