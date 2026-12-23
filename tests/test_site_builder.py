"""Tests for scripts/build_site_content.py."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "build_site_content.py"

_SPEC = importlib.util.spec_from_file_location("build_site_content", SCRIPT_PATH)
assert _SPEC and _SPEC.loader
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)

_MD_LINK_OR_CODE_RE = re.compile(
    r"(`[^`\n]+`)"
    r"|!?\[(?:`[^`\n]+`|[^\]])*\]\(([^)\s]+)\)"
)


def _iter_prose_links(md_text: str) -> list[str]:
    links: list[str] = []
    in_fence = False
    for line in md_text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for match in _MD_LINK_OR_CODE_RE.finditer(line):
            if match.group(2) is not None:
                links.append(match.group(2))
    return links


def test_build_site_content_generates_complete_tree(tmp_path: Path) -> None:
    _MOD.build_site_content(output_dir=tmp_path, repo_root=REPO_ROOT)

    for rel in ("index.md", "benchmarks.md", "zh-CN/index.md", "zh-CN/benchmarks.md"):
        assert (tmp_path / rel).is_file(), f"Missing {rel}"

    assert len(list((tmp_path / "guide").glob("*.md"))) == 7
    assert len(list((tmp_path / "zh-CN" / "guide").glob("*.md"))) == 7
    assert len(list((tmp_path / "primitives").glob("*.md"))) == 6
    assert len(list((tmp_path / "zh-CN" / "primitives").glob("*.md"))) == 6

    for asset in (
        "public/favicon.svg",
        "public/.nojekyll",
        "public/assets/demo_comparison.gif",
        "public/assets/harness_architecture.svg",
        "public/assets/social_preview.png",
        "public/results/ablation_chart.svg",
    ):
        assert (tmp_path / asset).is_file(), f"Missing {asset}"


def test_staged_links_have_zero_relative_escapes_and_resolve(tmp_path: Path) -> None:
    _MOD.build_site_content(output_dir=tmp_path, repo_root=REPO_ROOT)

    py_blob_links = 0
    for md_file in sorted(tmp_path.rglob("*.md")):
        text = md_file.read_text(encoding="utf-8")
        for target in _iter_prose_links(text):
            assert not target.startswith("../../"), f"Unrewritten link in {md_file}: {target}"
            assert not target.startswith("../en/"), f"Unrewritten link in {md_file}: {target}"
            assert not target.startswith("../zh-CN/"), f"Unrewritten link in {md_file}: {target}"

            if target.startswith("https://github.com/xiaoyuCR7/agent-harness-lab/blob/main/"):
                if target.endswith(".py"):
                    py_blob_links += 1
                continue
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue

            clean = target.split("#", 1)[0]
            assert clean.startswith("/"), f"Unexpected non-root link in {md_file}: {target}"
            if clean == "/":
                assert (tmp_path / "index.md").is_file()
            elif clean == "/zh-CN/":
                assert (tmp_path / "zh-CN" / "index.md").is_file()
            elif clean.startswith(("/assets/", "/results/")):
                assert (tmp_path / "public" / clean.lstrip("/")).is_file(), (
                    f"Missing asset {clean} referenced by {md_file}"
                )
            else:
                assert (tmp_path / f"{clean.lstrip('/')}.md").is_file(), (
                    f"Broken internal route {clean} referenced by {md_file}"
                )

    assert py_blob_links >= 12


def test_generated_pages_match_benchmark_summary(tmp_path: Path) -> None:
    _MOD.build_site_content(output_dir=tmp_path, repo_root=REPO_ROOT)
    summary = json.loads((REPO_ROOT / "results" / "benchmark_summary.json").read_text())
    p = summary["primitives"]

    expected_tokens = [
        f"{p['02_lazy_tool_schema']['naive']['cumulative_schema_tokens']:,}",
        f"{p['02_lazy_tool_schema']['hardened']['cumulative_schema_tokens']:,}",
        f"{p['03_output_pagination']['naive']['total_initial_tokens']:,}",
        f"{p['04_subagent_isolation']['hardened']['parent_tokens']:,}",
        (
            f"{p['06_permission_sandbox']['hardened']['unsafe_blocked']}/"
            f"{p['06_permission_sandbox']['hardened']['unsafe_total']}"
        ),
    ]
    for rel in ("index.md", "benchmarks.md", "zh-CN/index.md", "zh-CN/benchmarks.md"):
        content = (tmp_path / rel).read_text(encoding="utf-8")
        for token in expected_tokens:
            assert token in content, f"Expected {token!r} in {rel}"
