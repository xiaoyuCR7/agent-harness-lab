# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-23

### Added
- Initial zero-framework Python 3.11+ MVP for **Agent Harness Lab**.
- `primitives/01_context_compaction/` (`naive.py` vs. `hardened.py` with constraint anchors, file-edit tracking, open-error retention, `PreCompact` hook callback, and cache-friendly prefix ordering).
- `primitives/02_lazy_tool_schema/` (`naive.py` vs. `hardened.py` with BM25/regex deferred discovery, deterministic JSON serialization, and append-only cache-stable schema loading).
- `primitives/03_output_pagination/` (`naive.py` vs. `hardened.py` with head/tail previews, spill-to-disk artifact handles, explicit truncation markers, and opaque cursor-based pagination).
- Unified offline deterministic replay runner (`eval/runner.py`), tokenizer/metric helpers (`eval/metrics.py`), optional `--live` provider adapter stub, and Markdown + SVG chart generator (`eval/report.py`).
- Self-contained fixtures (`fixtures/refactoring_session.json`, `fixtures/tool_catalog_40.json`, `fixtures/build_test_logs.json`).
- Reproducible benchmark artifacts in `results/` (`benchmark_summary.json`, `benchmark_table.md`, `ablation_chart.svg`).
- `pytest` suite covering all three primitives, edge cases, deterministic metrics, and end-to-end runner verification.
- English (`README.md`) and Simplified Chinese (`README.zh-CN.md`) documentation with late-2026 harness landscape analysis.
