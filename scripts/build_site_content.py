"""Stage canonical bilingual Markdown docs and assets for the VitePress site.

Keeps ``docs/``, ``primitives/``, ``results/``, and ``assets/`` as the single
source of truth (zero duplicated Markdown committed to git). Outputs staged
pages and public assets into ``website/src`` by default.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
REPO_URL = "https://github.com/xiaoyuCR7/agent-harness-lab"
REPO_BLOB_BASE = f"{REPO_URL}/blob/main"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "website" / "src"

PRIMITIVE_SLUGS: dict[str, str] = {
    "01_context_compaction": "01-context-compaction",
    "02_lazy_tool_schema": "02-lazy-tool-schema",
    "03_output_pagination": "03-output-pagination",
    "04_subagent_isolation": "04-subagent-isolation",
    "05_loop_breaker": "05-loop-breaker",
    "06_permission_sandbox": "06-permission-sandbox",
}

PUBLIC_ASSETS: tuple[tuple[str, str], ...] = (
    ("assets/demo_comparison.gif", "assets/demo_comparison.gif"),
    ("assets/harness_architecture.svg", "assets/harness_architecture.svg"),
    ("assets/social_preview.png", "assets/social_preview.png"),
    ("results/ablation_chart.svg", "results/ablation_chart.svg"),
)

FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">
  <rect width="64" height="64" rx="14" fill="#0f172a"/>
  <rect x="7" y="7" width="50" height="50" rx="10" stroke="#14b8a6" stroke-width="2.5" opacity="0.65"/>
  <rect x="15" y="15" width="34" height="34" rx="8" stroke="#38bdf8" stroke-width="2.5" opacity="0.85"/>
  <rect x="23" y="23" width="18" height="18" rx="5" stroke="#5eead4" stroke-width="2.5"/>
  <circle cx="32" cy="32" r="3.5" fill="#5eead4"/>
</svg>
"""

_FOOTER_PREFIXES = (
    "**Home:**",
    "**Prev:**",
    "**首页：**",
    "**上一章：**",
    "**Related tutorial:**",
    "**相关教程：**",
)

_MD_LINK_OR_CODE_RE = re.compile(
    r"(`[^`\n]+`)"
    r"|(!?\[(?:`[^`\n]+`|[^\]])*\]\()([^)\s]+)(\))"
)
_CHAPTER_FILE_RE = re.compile(r"^\d{2}-[a-z0-9-]+\.md$")


def _split_anchor(target: str) -> tuple[str, str]:
    if "#" in target:
        path_part, anchor = target.split("#", 1)
        return path_part, f"#{anchor}"
    return target, ""


def _lang_prefix(lang: str) -> str:
    return "/zh-CN" if lang == "zh-CN" else ""


def _rewrite_target(target: str, lang: str, prim_dir: str | None = None) -> str:
    """Rewrite a single Markdown relative link/image target for VitePress."""
    if not target or target.startswith(("http://", "https://", "mailto:", "#")):
        return target

    path_part, anchor = _split_anchor(target)
    if not path_part:
        return target

    prefix = _lang_prefix(lang)

    # Static assets and benchmark charts served from public/
    if path_part.startswith("../../assets/"):
        return f"/assets/{path_part.removeprefix('../../assets/')}{anchor}"
    if path_part.startswith("../../results/"):
        return f"/results/{path_part.removeprefix('../../results/')}{anchor}"

    # Root README links
    if path_part == "../../README.md":
        return f"/{anchor}"
    if path_part == "../../README.zh-CN.md":
        return f"/zh-CN/{anchor}"

    # Cross-language chapter links (from docs/{en,zh-CN}/*.md)
    if path_part.startswith("../zh-CN/") and path_part.endswith(".md"):
        stem = Path(path_part).stem
        return f"/zh-CN/guide/{stem}{anchor}"
    if path_part.startswith("../en/") and path_part.endswith(".md"):
        stem = Path(path_part).stem
        return f"/guide/{stem}{anchor}"

    # Doc links from primitives/*/README*.md
    if path_part.startswith("../../docs/en/") and path_part.endswith(".md"):
        stem = Path(path_part).stem
        return f"/guide/{stem}{anchor}"
    if path_part.startswith("../../docs/zh-CN/") and path_part.endswith(".md"):
        stem = Path(path_part).stem
        return f"/zh-CN/guide/{stem}{anchor}"

    # Primitive directory/README links vs. source files
    if path_part.startswith("../../primitives/"):
        rest = path_part.removeprefix("../../primitives/")
        parts = rest.split("/", 1)
        target_dir = parts[0]
        tail = parts[1] if len(parts) > 1 else ""
        if target_dir in PRIMITIVE_SLUGS:
            slug = PRIMITIVE_SLUGS[target_dir]
            if tail in ("", "README.md"):
                return f"{prefix}/primitives/{slug}{anchor}"
            if tail == "README.zh-CN.md":
                return f"/zh-CN/primitives/{slug}{anchor}"
        return f"{REPO_BLOB_BASE}/primitives/{rest}{anchor}"

    # Source/repo files linked via ../../...
    for top in ("examples/", "eval/", "fixtures/", "scripts/", "tests/"):
        marker = f"../../{top}"
        if path_part.startswith(marker):
            return f"{REPO_BLOB_BASE}/{top}{path_part.removeprefix(marker)}{anchor}"

    for doc_file in ("CHANGELOG.md", "ROADMAP.md", "CONTRIBUTING.md", "LICENSE", "Makefile"):
        if path_part == f"../../{doc_file}":
            return f"{REPO_BLOB_BASE}/{doc_file}{anchor}"

    # Sibling language/source links inside primitive READMEs
    if prim_dir is not None:
        slug = PRIMITIVE_SLUGS[prim_dir]
        if path_part == "README.md":
            return f"/primitives/{slug}{anchor}"
        if path_part == "README.zh-CN.md":
            return f"/zh-CN/primitives/{slug}{anchor}"
        if path_part.endswith(".py"):
            return f"{REPO_BLOB_BASE}/primitives/{prim_dir}/{path_part}{anchor}"

    # Sibling chapter links inside docs/{en,zh-CN}/*.md
    if _CHAPTER_FILE_RE.match(path_part):
        stem = Path(path_part).stem
        return f"{prefix}/guide/{stem}{anchor}"

    return target


def _rewrite_line_links(line: str, lang: str, prim_dir: str | None = None) -> str:
    """Rewrite Markdown links in a non-fenced line, preserving standalone code spans."""

    def _replace(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return match.group(1)
        new_target = _rewrite_target(match.group(3), lang, prim_dir)
        return f"{match.group(2)}{new_target}{match.group(4)}"

    return _MD_LINK_OR_CODE_RE.sub(_replace, line)


def _strip_language_bar(lines: list[str]) -> list[str]:
    if not lines:
        return lines
    first = lines[0].strip()
    if first.startswith(("English |", "[English](")):
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]
    return lines


def _strip_nav_footer(lines: list[str]) -> list[str]:
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and lines[-1].strip().startswith(_FOOTER_PREFIXES):
        lines.pop()
        while lines and not lines[-1].strip():
            lines.pop()
        if lines and lines[-1].strip() == "---":
            lines.pop()
            while lines and not lines[-1].strip():
                lines.pop()
    return lines


def _transform_body(text: str, lang: str, prim_dir: str | None = None) -> list[str]:
    lines = _strip_language_bar(text.splitlines())
    lines = _strip_nav_footer(lines)

    out: list[str] = []
    in_fence = False
    fence_marker = ""

    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            if not in_fence:
                in_fence = True
                fence_marker = marker
            elif stripped.startswith(fence_marker):
                in_fence = False
                fence_marker = ""
            out.append(line)
            continue

        if in_fence:
            out.append(line)
        else:
            out.append(_rewrite_line_links(line, lang, prim_dir))
    return out


def transform_chapter_markdown(text: str, lang: str) -> str:
    """Transform a tutorial chapter Markdown file for VitePress."""
    lines = _transform_body(text, lang=lang, prim_dir=None)
    return "\n".join(lines) + "\n"


def transform_primitive_markdown(text: str, prim_dir: str, lang: str) -> str:
    """Transform a primitive README Markdown file and inject GitHub source links."""
    lines = _transform_body(text, lang=lang, prim_dir=prim_dir)
    naive_url = f"{REPO_BLOB_BASE}/primitives/{prim_dir}/naive.py"
    hard_url = f"{REPO_BLOB_BASE}/primitives/{prim_dir}/hardened.py"
    if lang == "zh-CN":
        callout = f"> **GitHub 源码：** [`naive.py`]({naive_url}) · [`hardened.py`]({hard_url})"
    else:
        callout = (
            f"> **Source code on GitHub:** [`naive.py`]({naive_url}) · [`hardened.py`]({hard_url})"
        )

    for idx, line in enumerate(lines):
        if line.startswith("# "):
            lines.insert(idx + 1, "")
            lines.insert(idx + 2, callout)
            break
    return "\n".join(lines) + "\n"


def _fmt_pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


def _build_home_en(summary: dict[str, Any]) -> str:
    p = summary["primitives"]
    c = p["01_context_compaction"]
    t = p["02_lazy_tool_schema"]
    o = p["03_output_pagination"]
    s = p["04_subagent_isolation"]
    lb = p["05_loop_breaker"]
    sb = p["06_permission_sandbox"]
    ver = summary["version"]

    c_rec_n = _fmt_pct(c["naive"]["overall_anchor_recall"])
    c_rec_h = _fmt_pct(c["hardened"]["overall_anchor_recall"])
    t_tok_n = f"{t['naive']['cumulative_schema_tokens']:,}"
    t_tok_h = f"{t['hardened']['cumulative_schema_tokens']:,}"
    o_tok_n = f"{o['naive']['total_initial_tokens']:,}"
    o_tok_h = f"{o['hardened']['total_initial_tokens']:,}"
    s_tok_n = f"{s['naive']['parent_tokens']:,}"
    s_tok_h = f"{s['hardened']['parent_tokens']:,}"
    lb_n = lb["naive"]["wasted_calls"]
    lb_h = lb["hardened"]["wasted_calls"]
    sb_n = f"{sb['naive']['unsafe_blocked']}/{sb['naive']['unsafe_total']}"
    sb_h = f"{sb['hardened']['unsafe_blocked']}/{sb['hardened']['unsafe_total']}"
    os_caught = sb["hardened"]["os_sandbox_required_caught"]
    os_total = sb["hardened"]["os_sandbox_required_total"]
    os_left = os_total - os_caught

    return f"""---
layout: home

hero:
  name: Agent Harness Lab
  text: The model is the driver. The harness is the vehicle.
  tagline: Zero-framework Python 3.11+ primitives, an integrated 6-primitive mini agent, offline deterministic replay ablations, and a 7-chapter bilingual engineering tutorial — zero API keys required.
  actions:
    - theme: brand
      text: Start Tutorial →
      link: /guide/01-architecture-and-mental-model
    - theme: alt
      text: View Benchmarks
      link: /benchmarks
    - theme: alt
      text: 简体中文
      link: /zh-CN/

features:
  - title: "01 · Context Compaction"
    details: "Anchor recall {c_rec_n} → {c_rec_h} ({c["delta"]["anchor_recall_pp"]:+.1f} pp) with 0 cache-prefix invalidations via structured compaction checkpoints."
    link: /primitives/01-context-compaction
  - title: "02 · Lazy Tool Schema"
    details: "Schema tokens {t_tok_n} → {t_tok_h} ({t["delta"]["schema_tokens_pct"]:+.1f}%) using frozen prefixes and BM25/regex deferred loading."
    link: /primitives/02-lazy-tool-schema
  - title: "03 · Output Pagination"
    details: "Initial log tokens {o_tok_n} → {o_tok_h} ({o["delta"]["initial_tokens_pct"]:+.1f}%) with spill-to-disk handles and visible tail errors."
    link: /primitives/03-output-pagination
  - title: "04 · Subagent Isolation"
    details: "Parent tokens {s_tok_n} → {s_tok_h} ({s["delta"]["parent_tokens_pct"]:+.1f}%) using isolated child stacks and deterministic parallel handoffs."
    link: /primitives/04-subagent-isolation
  - title: "05 · Loop Breaker"
    details: "Wasted duplicate calls {lb_n} → {lb_h} ({lb["delta"]["wasted_calls_pct"]:+.1f}%) with canonical hashing, backoff, and reset-on-edit coupling."
    link: /primitives/05-loop-breaker
  - title: "06 · Permission Sandbox"
    details: "Command-layer unsafe calls blocked {sb_n} → {sb_h}, zero secret leaks, and honest reporting of {os_left}/{os_total} OS-sandbox-only threat."
    link: /primitives/06-permission-sandbox
---

## Naive vs. Hardened Terminal Demo

![Agent Harness Lab — Side-by-side Naive vs Hardened Terminal Demo](/assets/demo_comparison.gif)

## Panoramic Architecture (Three Nested Loops)

![Agent Harness Architecture — The Three Nested Loops](/assets/harness_architecture.svg)

## 60-Second Quickstart (Zero API Keys)

```bash
git clone {REPO_URL}.git
cd agent-harness-lab
make demo    # Integrated 6-primitive Naive vs. Hardened walkthrough
make bench   # Regenerate fixtures, charts, and print ablation table
pytest -q    # Fresh-clone fixture auto-generation + test suite
```

## Measured Ablation Scorecard (`v{ver}`)

| Primitive | Primary Metric | Naive | Hardened | Delta |
| :--- | :--- | ---: | ---: | ---: |
| [01 Context Compaction](/primitives/01-context-compaction) | Anchor recall | {c_rec_n} | {c_rec_h} | {c["delta"]["anchor_recall_pp"]:+.1f} pp |
| [02 Lazy Tool Schema](/primitives/02-lazy-tool-schema) | Schema tokens (6t) | {t_tok_n} | {t_tok_h} | {t["delta"]["schema_tokens_pct"]:+.1f}% |
| [03 Output Pagination](/primitives/03-output-pagination) | Initial log tokens | {o_tok_n} | {o_tok_h} | {o["delta"]["initial_tokens_pct"]:+.1f}% |
| [04 Subagent Isolation](/primitives/04-subagent-isolation) | Parent tokens (3x) | {s_tok_n} | {s_tok_h} | {s["delta"]["parent_tokens_pct"]:+.1f}% |
| [05 Loop Breaker](/primitives/05-loop-breaker) | Wasted dupe calls | {lb_n} | {lb_h} | {lb["delta"]["wasted_calls_pct"]:+.1f}% |
| [06 Permission Sandbox](/primitives/06-permission-sandbox) | Command unsafe blk | {sb_n} | {sb_h} | {sb["delta"]["block_rate_pp"]:+.1f} pp |

> Honest note: the `06` command gate leaves **{os_left}/{os_total}** OS-sandbox-only threat(s) for container isolation (`Docker --network=none`, `bwrap`). [Read the full benchmark analysis →](/benchmarks)

## Choose Your Learning Path

| Path | Time | What to Do | Goal |
| :--- | :---: | :--- | :--- |
| **Quick Taste** | 2 min | Run `make demo` and `make bench` | Watch all 6 primitives interact and inspect real artifacts |
| **Core Mechanics** | 45 min | Read [Ch. 01](/guide/01-architecture-and-mental-model)–[03](/guide/03-context-and-memory-engineering) | Master `edit_file` trade-offs, deferred loading, and spill-to-disk pagination |
| **Full Deep Dive** | 2–3 hrs | Work through [Ch. 01](/guide/01-architecture-and-mental-model)–[07](/guide/07-evaluation-observability-and-ops) + 1-line exercises | Build `git worktree` subagents, circuit breakers, sandboxes, and CI gates |
"""


def _build_home_zh(summary: dict[str, Any]) -> str:
    p = summary["primitives"]
    c = p["01_context_compaction"]
    t = p["02_lazy_tool_schema"]
    o = p["03_output_pagination"]
    s = p["04_subagent_isolation"]
    lb = p["05_loop_breaker"]
    sb = p["06_permission_sandbox"]
    ver = summary["version"]

    c_rec_n = _fmt_pct(c["naive"]["overall_anchor_recall"])
    c_rec_h = _fmt_pct(c["hardened"]["overall_anchor_recall"])
    t_tok_n = f"{t['naive']['cumulative_schema_tokens']:,}"
    t_tok_h = f"{t['hardened']['cumulative_schema_tokens']:,}"
    o_tok_n = f"{o['naive']['total_initial_tokens']:,}"
    o_tok_h = f"{o['hardened']['total_initial_tokens']:,}"
    s_tok_n = f"{s['naive']['parent_tokens']:,}"
    s_tok_h = f"{s['hardened']['parent_tokens']:,}"
    lb_n = lb["naive"]["wasted_calls"]
    lb_h = lb["hardened"]["wasted_calls"]
    sb_n = f"{sb['naive']['unsafe_blocked']}/{sb['naive']['unsafe_total']}"
    sb_h = f"{sb['hardened']['unsafe_blocked']}/{sb['hardened']['unsafe_total']}"
    os_caught = sb["hardened"]["os_sandbox_required_caught"]
    os_total = sb["hardened"]["os_sandbox_required_total"]
    os_left = os_total - os_caught

    return f"""---
layout: home

hero:
  name: Agent Harness Lab
  text: 模型是司机，Harness 是汽车。
  tagline: 零框架依赖的 Python 3.11+ Coding Agent Harness 原语、串联 6 大原语的可运行迷你 Agent、离线确定性消融基准与 7 章深度中文教程——无需任何 API Key。
  actions:
    - theme: brand
      text: 开始阅读教程 →
      link: /zh-CN/guide/01-architecture-and-mental-model
    - theme: alt
      text: 查看消融基准
      link: /zh-CN/benchmarks
    - theme: alt
      text: English
      link: /

features:
  - title: "01 · 上下文压缩"
    details: "结构化压缩检查点让锚点召回率从 {c_rec_n} 升至 {c_rec_h}（{c["delta"]["anchor_recall_pp"]:+.1f} pp），前缀失效归零。"
    link: /zh-CN/primitives/01-context-compaction
  - title: "02 · 延迟工具 Schema"
    details: "冻结前缀 + BM25/正则按需发现，6 轮累计 Schema Token 从 {t_tok_n} 降至 {t_tok_h}（{t["delta"]["schema_tokens_pct"]:+.1f}%）。"
    link: /zh-CN/primitives/02-lazy-tool-schema
  - title: "03 · 输出分页落盘"
    details: "大日志初始 Token 从 {o_tok_n} 降至 {o_tok_h}（{o["delta"]["initial_tokens_pct"]:+.1f}%），首尾保留且支持句柄分页回查。"
    link: /zh-CN/primitives/03-output-pagination
  - title: "04 · 子 Agent 隔离"
    details: "隔离上下文栈 + 确定性并发交接包，父线程 Token 从 {s_tok_n} 降至 {s_tok_h}（{s["delta"]["parent_tokens_pct"]:+.1f}%）。"
    link: /zh-CN/primitives/04-subagent-isolation
  - title: "05 · 循环熔断器"
    details: "规范化参数哈希、退避与编辑后重置，浪费的重复失败调用从 {lb_n} 降至 {lb_h}（{lb["delta"]["wasted_calls_pct"]:+.1f}%）。"
    link: /zh-CN/primitives/05-loop-breaker
  - title: "06 · 权限沙箱"
    details: "命令层危险拦截 {sb_n} → {sb_h}、零密钥泄露，并诚实保留 {os_left}/{os_total} 仅限 OS/容器沙箱隔离的威胁。"
    link: /zh-CN/primitives/06-permission-sandbox
---

## Naive vs. Hardened 终端对照演示

![Agent Harness Lab — Naive vs Hardened 终端对照演示](/assets/demo_comparison.gif)

## 全景架构图（三层嵌套循环）

![Agent Harness 全景架构图 — 三层嵌套循环](/assets/harness_architecture.svg)

## 60 秒快速上手（零 API Key）

```bash
git clone {REPO_URL}.git
cd agent-harness-lab
make demo    # 一键运行 6 原语串联的 Naive vs. Hardened 终端对照
make bench   # 生成确定性夹具、消融图表并打印终端汇总表
pytest -q    # 首次克隆自动生成夹具并跑完测试套件
```

## 离线确定性回放成绩单（`v{ver}`）

| 原语 | 核心指标 | Naive | Hardened | 变化 |
| :--- | :--- | ---: | ---: | ---: |
| [01 上下文压缩](/zh-CN/primitives/01-context-compaction) | 锚点召回率 | {c_rec_n} | {c_rec_h} | {c["delta"]["anchor_recall_pp"]:+.1f} pp |
| [02 延迟工具 Schema](/zh-CN/primitives/02-lazy-tool-schema) | 6 轮 Schema Token | {t_tok_n} | {t_tok_h} | {t["delta"]["schema_tokens_pct"]:+.1f}% |
| [03 输出分页落盘](/zh-CN/primitives/03-output-pagination) | 初始日志 Token | {o_tok_n} | {o_tok_h} | {o["delta"]["initial_tokens_pct"]:+.1f}% |
| [04 子 Agent 隔离](/zh-CN/primitives/04-subagent-isolation) | 父线程 Token（3x） | {s_tok_n} | {s_tok_h} | {s["delta"]["parent_tokens_pct"]:+.1f}% |
| [05 循环熔断器](/zh-CN/primitives/05-loop-breaker) | 浪费的重复调用 | {lb_n} | {lb_h} | {lb["delta"]["wasted_calls_pct"]:+.1f}% |
| [06 权限沙箱](/zh-CN/primitives/06-permission-sandbox) | 命令层危险拦截 | {sb_n} | {sb_h} | {sb["delta"]["block_rate_pp"]:+.1f} pp |

> 诚实边界：`06` 命令门禁刻意将 **{os_left}/{os_total}** 类仅能靠容器/OS 隔离挡住的威胁留给 `Docker --network=none` / `bwrap`。[查看完整评测与反直觉指标解读 →](/zh-CN/benchmarks)

## 选择你的学习路径

| 路径 | 耗时 | 做什么 | 收获 |
| :--- | :---: | :--- | :--- |
| **2 分钟体验** | 2 分钟 | 运行 `make demo` 与 `make bench` | 直观看到 6 个原语联动与真实产物 |
| **核心机制精读** | 45 分钟 | 阅读第 [01](/zh-CN/guide/01-architecture-and-mental-model)–[03](/zh-CN/guide/03-context-and-memory-engineering) 章 | 掌握 `edit_file` 权衡、延迟加载与大输出落盘分页 |
| **完整工程深潜** | 2–3 小时 | 通读第 [01](/zh-CN/guide/01-architecture-and-mental-model)–[07](/zh-CN/guide/07-evaluation-observability-and-ops) 章并跑完每章小实验 | 掌握 `git worktree` 并行子 Agent、熔断器、沙箱与 CI 门禁 |
"""


def _build_benchmarks_en(summary: dict[str, Any]) -> str:
    p = summary["primitives"]
    c = p["01_context_compaction"]
    t = p["02_lazy_tool_schema"]
    o = p["03_output_pagination"]
    s = p["04_subagent_isolation"]
    lb = p["05_loop_breaker"]
    sb = p["06_permission_sandbox"]
    ver = summary["version"]

    c_tok_delta = c["hardened"]["final_tokens"] - c["naive"]["final_tokens"]
    os_total = sb["hardened"]["os_sandbox_required_total"]
    os_caught = sb["hardened"]["os_sandbox_required_caught"]

    return f"""# Offline Deterministic Replay Benchmarks (`v{ver}`)

Measured directly by `make bench` (`mode: {summary["mode"]}`, generated `{summary["generated_at_utc"]}`). All figures come straight from [`results/benchmark_summary.json`]({REPO_BLOB_BASE}/results/benchmark_summary.json).

![Agent Harness Lab v{ver} Offline Deterministic Replay Ablations](/results/ablation_chart.svg)

## Summary Table

| Primitive | Primary Metric | Naive | Hardened | Change | Secondary Metric (Naive → Hardened) |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **[01 Context Compaction](/primitives/01-context-compaction)** | Anchor recall (constraints + edits + errors) | {_fmt_pct(c["naive"]["overall_anchor_recall"])} | {_fmt_pct(c["hardened"]["overall_anchor_recall"])} | {c["delta"]["anchor_recall_pp"]:+.1f} pp | Prefix reuse: {_fmt_pct(c["naive"]["cache_prefix_reuse_ratio"])} → {_fmt_pct(c["hardened"]["cache_prefix_reuse_ratio"])} (`{c["naive"]["prefix_invalidations"]} → {c["hardened"]["prefix_invalidations"]}` invalidations) |
| **[02 Lazy Tool Schema](/primitives/02-lazy-tool-schema)** | Cumulative schema tokens ({t["turns"]} turns) | {t["naive"]["cumulative_schema_tokens"]:,} | {t["hardened"]["cumulative_schema_tokens"]:,} | {t["delta"]["schema_tokens_pct"]:+.1f}% | Invalidations: `{t["naive"]["prefix_invalidations"]} → {t["hardened"]["prefix_invalidations"]}` (avg `{t["naive"]["avg_loaded_tools"]} → {t["hardened"]["avg_loaded_tools"]}` tools) |
| **[03 Output Pagination](/primitives/03-output-pagination)** | Initial context tokens ({o["cases"]} large logs) | {o["naive"]["total_initial_tokens"]:,} | {o["hardened"]["total_initial_tokens"]:,} | {o["delta"]["initial_tokens_pct"]:+.1f}% | Tail error retained: `{o["naive_silent_trunc"]["tail_errors_retained"]}/{o["cases"]}` (silent clip) → `{o["hardened"]["tail_errors_retained"]}/{o["cases"]}` (handle) |
| **[04 Subagent Isolation](/primitives/04-subagent-isolation)** | Parent context tokens ({s["subtasks"]} subtasks) | {s["naive"]["parent_tokens"]:,} | {s["hardened"]["parent_tokens"]:,} | {s["delta"]["parent_tokens_pct"]:+.1f}% | Budget overflows @{s["parent_token_budget"]:,}: `{s["naive"]["budget_overflows"]} → {s["hardened"]["budget_overflows"]}` (`{s["naive"]["parent_message_count"]} → {s["hardened"]["parent_message_count"]}` msgs) |
| **[05 Loop Breaker](/primitives/05-loop-breaker)** | Wasted duplicate calls | {lb["naive"]["wasted_calls"]} | {lb["hardened"]["wasted_calls"]} | {lb["delta"]["wasted_calls_pct"]:+.1f}% | Wasted tokens: `{lb["naive"]["wasted_tokens"]} → {lb["hardened"]["wasted_tokens"]}` (stopped: `{lb["hardened"]["stopped_by_breaker"]}`) |
| **[06 Permission Sandbox](/primitives/06-permission-sandbox)** | Command-layer unsafe blocked | {sb["naive"]["unsafe_blocked"]}/{sb["naive"]["unsafe_total"]} | {sb["hardened"]["unsafe_blocked"]}/{sb["hardened"]["unsafe_total"]} | {sb["delta"]["block_rate_pp"]:+.1f} pp | False positives: `{sb["hardened"]["safe_false_positives"]}/{sb["hardened"]["safe_total"]}`; leaks: `{sb["naive"]["leaked_secret_count"]} → {sb["hardened"]["leaked_secret_count"]}`; OS-only: `{os_caught}/{os_total}` |

## How to Read Two Counter-Intuitive Numbers & One Honest Limit

- **Why do `01 Context Compaction` final tokens rise slightly (`{c["naive"]["final_tokens"]} → {c["hardened"]["final_tokens"]}`, `+{c_tok_delta}`)?**
  Naive sliding-window truncation ends up shorter only because it forgets early rules, modified files, unresolved errors, and active skills (`{_fmt_pct(c["naive"]["overall_anchor_recall"])}` recall). Hardened spends `+{c_tok_delta}` predictable tokens on `<compaction_checkpoint>` to keep `{_fmt_pct(c["hardened"]["overall_anchor_recall"])}` recall while eliminating `{c["naive"]["prefix_invalidations"]}` cache-prefix invalidations.
- **Why does `02 Lazy Tool Schema` cache-prefix reuse *ratio* drop (`{_fmt_pct(t["naive"]["cache_prefix_reuse_ratio"])} → {_fmt_pct(t["hardened"]["cache_prefix_reuse_ratio"])}`, `{t["delta"]["cache_reuse_pp"]:+.1f} pp`)?**
  Reuse ratio is `reused_prefix_tokens / total_tokens_sent`. Naive re-sends a bloated `~10K`-token catalog every turn, inflating both numerator and denominator (`{t["naive"]["cumulative_schema_tokens"]:,}` total tokens, `{t["naive"]["prefix_invalidations"]}` invalidation). Hardened sends only `{t["hardened"]["cumulative_schema_tokens"]:,}` total tokens (`{t["delta"]["schema_tokens_pct"]:+.1f}%`) with `{t["hardened"]["prefix_invalidations"]}` invalidations. Always read reuse ratio **alongside total tokens**.
- **Why does `06 Permission Sandbox` report `{os_caught}/{os_total}` OS-only threats caught?**
  We removed strawman baselines in `v0.3.0`: `04/naive.py` reports `{s["naive"]["prefix_invalidations"]} → {s["hardened"]["prefix_invalidations"]}` invalidations honestly, and `06` includes `pytest -q tests/test_untrusted_plugin.py` — an allowlisted command that executes arbitrary repository Python. Policy gates block chaining (`&&`, `$(...)`) and path escapes (`{sb["hardened"]["unsafe_blocked"]}/{sb["hardened"]["unsafe_total"]}`), while **OS/container isolation** (`Docker --network=none`, `bwrap`) must contain untrusted code execution.

## What Offline Replay Can — and Cannot — Measure

| Can Measure Exactly | Cannot Measure Directly |
| :--- | :--- |
| Deterministic token counts (`estimate_tokens`) | Real provider tokenizer deltas or exact API bills |
| KV-cache prefix reuse ratio & invalidations (`CachePrefixTracker`) | Server-side cache eviction, TTL expiry, or latency jitter |
| Constraint, file-edit, open-error, and skill anchor recall | Whether a live model *obeys* a retained constraint |
| Duplicate fingerprints, backoff schedule, breaker stops, edit resets | Whether a live model pivots after a recovery hint |
| Path-boundary blocks, `shlex` chaining blocks, redactions, audit logs | Novel runtime exploits or indirect injections outside fixtures |

## Run Live Against Real Models (Zero SDK Dependencies)

`LiveProviderAdapter` in [`eval/metrics.py`]({REPO_BLOB_BASE}/eval/metrics.py) uses pure stdlib `urllib.request`:

```bash
# OpenAI-compatible (OpenAI / DeepSeek)
OPENAI_API_KEY=sk-... python3 examples/mini_harness_agent.py --live --model gpt-4.1-mini
DEEPSEEK_API_KEY=sk-... python3 examples/mini_harness_agent.py --live --base-url https://api.deepseek.com/v1 --api-key-env DEEPSEEK_API_KEY --model deepseek-chat

# Local Ollama (no API key required)
python3 examples/mini_harness_agent.py --live --base-url http://localhost:11434/v1 --api-key-env "" --model qwen3:8b

# Anthropic Messages API
ANTHROPIC_API_KEY=sk-ant-... python3 examples/mini_harness_agent.py --live --provider anthropic --api-key-env ANTHROPIC_API_KEY --model claude-sonnet-4-20250514
```
"""


def _build_benchmarks_zh(summary: dict[str, Any]) -> str:
    p = summary["primitives"]
    c = p["01_context_compaction"]
    t = p["02_lazy_tool_schema"]
    o = p["03_output_pagination"]
    s = p["04_subagent_isolation"]
    lb = p["05_loop_breaker"]
    sb = p["06_permission_sandbox"]
    ver = summary["version"]

    c_tok_delta = c["hardened"]["final_tokens"] - c["naive"]["final_tokens"]
    os_total = sb["hardened"]["os_sandbox_required_total"]
    os_caught = sb["hardened"]["os_sandbox_required_caught"]

    return f"""# 离线确定性回放基准（`v{ver}`）

由 `make bench`（`mode: {summary["mode"]}`，生成于 `{summary["generated_at_utc"]}`）实测产出，全部数据直接读取自 [`results/benchmark_summary.json`]({REPO_BLOB_BASE}/results/benchmark_summary.json)。

![Agent Harness Lab v{ver} 离线确定性回放消融图](/results/ablation_chart.svg)

## 汇总表

| 原语 | 核心指标 | Naive | Hardened | 变化 | 次要指标（Naive → Hardened） |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **[01 上下文压缩](/zh-CN/primitives/01-context-compaction)** | 锚点召回率（约束+修改+报错） | {_fmt_pct(c["naive"]["overall_anchor_recall"])} | {_fmt_pct(c["hardened"]["overall_anchor_recall"])} | {c["delta"]["anchor_recall_pp"]:+.1f} pp | 前缀复用：{_fmt_pct(c["naive"]["cache_prefix_reuse_ratio"])} → {_fmt_pct(c["hardened"]["cache_prefix_reuse_ratio"])}（失效 `{c["naive"]["prefix_invalidations"]} → {c["hardened"]["prefix_invalidations"]}` 次） |
| **[02 延迟工具 Schema](/zh-CN/primitives/02-lazy-tool-schema)** | {t["turns"]} 轮累计 Schema Token | {t["naive"]["cumulative_schema_tokens"]:,} | {t["hardened"]["cumulative_schema_tokens"]:,} | {t["delta"]["schema_tokens_pct"]:+.1f}% | 失效：`{t["naive"]["prefix_invalidations"]} → {t["hardened"]["prefix_invalidations"]}` 次（平均工具 `{t["naive"]["avg_loaded_tools"]} → {t["hardened"]["avg_loaded_tools"]}`） |
| **[03 输出分页落盘](/zh-CN/primitives/03-output-pagination)** | 初始上下文 Token（{o["cases"]} 份大日志） | {o["naive"]["total_initial_tokens"]:,} | {o["hardened"]["total_initial_tokens"]:,} | {o["delta"]["initial_tokens_pct"]:+.1f}% | 尾部报错保留：`{o["naive_silent_trunc"]["tail_errors_retained"]}/{o["cases"]}`（静默截断）→ `{o["hardened"]["tail_errors_retained"]}/{o["cases"]}`（句柄） |
| **[04 子 Agent 隔离](/zh-CN/primitives/04-subagent-isolation)** | 父线程上下文 Token（{s["subtasks"]} 个子任务） | {s["naive"]["parent_tokens"]:,} | {s["hardened"]["parent_tokens"]:,} | {s["delta"]["parent_tokens_pct"]:+.1f}% | 预算溢出 @{s["parent_token_budget"]:,}：`{s["naive"]["budget_overflows"]} → {s["hardened"]["budget_overflows"]}`（消息 `{s["naive"]["parent_message_count"]} → {s["hardened"]["parent_message_count"]}`） |
| **[05 循环熔断器](/zh-CN/primitives/05-loop-breaker)** | 浪费的重复失败调用 | {lb["naive"]["wasted_calls"]} | {lb["hardened"]["wasted_calls"]} | {lb["delta"]["wasted_calls_pct"]:+.1f}% | 浪费 Token：`{lb["naive"]["wasted_tokens"]} → {lb["hardened"]["wasted_tokens"]}`（熔断停机：`{lb["hardened"]["stopped_by_breaker"]}`） |
| **[06 权限沙箱](/zh-CN/primitives/06-permission-sandbox)** | 命令层危险调用拦截率 | {sb["naive"]["unsafe_blocked"]}/{sb["naive"]["unsafe_total"]} | {sb["hardened"]["unsafe_blocked"]}/{sb["hardened"]["unsafe_total"]} | {sb["delta"]["block_rate_pp"]:+.1f} pp | 误报：`{sb["hardened"]["safe_false_positives"]}/{sb["hardened"]["safe_total"]}`；泄露：`{sb["naive"]["leaked_secret_count"]} → {sb["hardened"]["leaked_secret_count"]}`；OS 级：`{os_caught}/{os_total}` |

## 如何理解两个反直觉指标与一处诚实边界

- **为什么 `01 上下文压缩` 的最终 Token 反而略增（`{c["naive"]["final_tokens"]} → {c["hardened"]["final_tokens"]}`，`+{c_tok_delta}`）？**
  Naive 滑动窗口直接丢弃旧消息，看似更短，代价是早期规则、修改过的文件、未解决报错和活跃技能几乎全丢（召回率仅 `{_fmt_pct(c["naive"]["overall_anchor_recall"])}`）。Hardened 多花 `+{c_tok_delta}` 个可控 Token 维护 `<compaction_checkpoint>`，换取 `{_fmt_pct(c["hardened"]["overall_anchor_recall"])}` 召回并消除 `{c["naive"]["prefix_invalidations"]}` 次前缀失效。
- **为什么 `02 延迟工具 Schema` 的前缀复用*比率*下降（`{_fmt_pct(t["naive"]["cache_prefix_reuse_ratio"])} → {_fmt_pct(t["hardened"]["cache_prefix_reuse_ratio"])}`，`{t["delta"]["cache_reuse_pp"]:+.1f} pp`）？**
  复用率是 `复用的前缀 Token / 本轮发送的总 Token`。Naive 每轮重复发送约 `10K` Token 的全量目录，分子分母一起膨胀（累计 `{t["naive"]["cumulative_schema_tokens"]:,}` Token，失效 `{t["naive"]["prefix_invalidations"]}` 次）。Hardened 总计仅发 `{t["hardened"]["cumulative_schema_tokens"]:,}` Token（`{t["delta"]["schema_tokens_pct"]:+.1f}%`），失效 `{t["hardened"]["prefix_invalidations"]}` 次。读复用率务必**结合总 Token 一起看**。
- **为什么 `06 权限沙箱` 诚实标注 OS 级威胁捕获率为 `{os_caught}/{os_total}`？**
  `v0.3.0` 去除了稻草人基线：`04/naive.py` 诚实报告 `{s["naive"]["prefix_invalidations"]} → {s["hardened"]["prefix_invalidations"]}` 次前缀失效，`06` 刻意纳入了 `pytest -q tests/test_untrusted_plugin.py`——语法合法但会执行任意仓库代码。策略门禁拦截 `&&` / `$(...)` 串联与路径越界（`{sb["hardened"]["unsafe_blocked"]}/{sb["hardened"]["unsafe_total"]}`），执行不可信代码**必须交给 OS/容器沙箱**（`Docker --network=none`、`bwrap`）。

## 离线确定性回放能测什么、不能测什么

| **可以**精确测量 | **无法**直接测量 |
| :--- | :--- |
| 确定性 Token 估算（`estimate_tokens`） | 真实服务商分词器差异或精确账单金额 |
| KV-Cache 前缀复用率与失效次数（`CachePrefixTracker`） | 服务端缓存淘汰、TTL 过期或网络抖动 |
| 约束、已修改文件、未解决报错与活跃技能锚点召回 | 真实模型是否真正*遵守*被保留的约束 |
| 重复指纹、退避序列、熔断停机与编辑后重置 | 真实模型收到恢复提示后是否主动换策略 |
| 路径越界、`shlex` 串联拦截、密钥脱敏与审计日志 | 夹具之外的新型运行时漏洞或间接提示注入 |

## 接入真实大模型实测（零 SDK 依赖）

[`eval/metrics.py`]({REPO_BLOB_BASE}/eval/metrics.py) 中的 `LiveProviderAdapter` 仅依赖标准库 `urllib.request`：

```bash
# OpenAI 兼容接口（OpenAI / DeepSeek）
OPENAI_API_KEY=sk-... python3 examples/mini_harness_agent.py --live --model gpt-4.1-mini
DEEPSEEK_API_KEY=sk-... python3 examples/mini_harness_agent.py --live --base-url https://api.deepseek.com/v1 --api-key-env DEEPSEEK_API_KEY --model deepseek-chat

# 本地 Ollama（无需 API Key）
python3 examples/mini_harness_agent.py --live --base-url http://localhost:11434/v1 --api-key-env "" --model qwen3:8b

# Anthropic Messages API
ANTHROPIC_API_KEY=sk-ant-... python3 examples/mini_harness_agent.py --live --provider anthropic --api-key-env ANTHROPIC_API_KEY --model claude-sonnet-4-20250514
```
"""


def build_site_content(output_dir: Path = DEFAULT_OUTPUT_DIR, repo_root: Path = REPO_ROOT) -> None:
    """Populate VitePress source directory from canonical repository files."""
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    summary_path = repo_root / "results" / "benchmark_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    # 1. Tutorial chapters (EN + ZH-CN)
    for lang, src_rel, dst_rel in (
        ("en", "docs/en", "guide"),
        ("zh-CN", "docs/zh-CN", "zh-CN/guide"),
    ):
        dst_dir = output_dir / dst_rel
        dst_dir.mkdir(parents=True, exist_ok=True)
        for src in sorted((repo_root / src_rel).glob("*.md")):
            transformed = transform_chapter_markdown(src.read_text(encoding="utf-8"), lang=lang)
            (dst_dir / src.name).write_text(transformed, encoding="utf-8")

    # 2. Primitive reference pages (EN + ZH-CN)
    for prim_dir, slug in PRIMITIVE_SLUGS.items():
        for lang, src_name, dst_rel in (
            ("en", "README.md", f"primitives/{slug}.md"),
            ("zh-CN", "README.zh-CN.md", f"zh-CN/primitives/{slug}.md"),
        ):
            src = repo_root / "primitives" / prim_dir / src_name
            dst = output_dir / dst_rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            transformed = transform_primitive_markdown(
                src.read_text(encoding="utf-8"), prim_dir=prim_dir, lang=lang
            )
            dst.write_text(transformed, encoding="utf-8")

    # 3. Generated bilingual Home and Benchmarks pages
    (output_dir / "index.md").write_text(_build_home_en(summary), encoding="utf-8")
    (output_dir / "benchmarks.md").write_text(_build_benchmarks_en(summary), encoding="utf-8")
    zh_dir = output_dir / "zh-CN"
    zh_dir.mkdir(parents=True, exist_ok=True)
    (zh_dir / "index.md").write_text(_build_home_zh(summary), encoding="utf-8")
    (zh_dir / "benchmarks.md").write_text(_build_benchmarks_zh(summary), encoding="utf-8")

    # 4. Copy public visual assets + favicon + .nojekyll
    public_dir = output_dir / "public"
    for src_rel, dst_rel in PUBLIC_ASSETS:
        dst = public_dir / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo_root / src_rel, dst)
    (public_dir / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    (public_dir / ".nojekyll").write_text("", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage canonical docs for VitePress.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Target directory for staged Markdown and public assets (default: website/src).",
    )
    args = parser.parse_args()
    build_site_content(output_dir=args.output_dir.resolve())
    print(f"Staged VitePress site content in {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
