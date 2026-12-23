# Changelog

All notable changes to this project will be documented in this file.

## [0.2.0] - 2026-12-23

### Added
- Completed remaining three flagship primitives with full parity (`naive.py`, `hardened.py`, `README.md`, `README.zh-CN.md`):
  - `primitives/04_subagent_isolation/` (isolated child message stacks + bounded structured handoff contract + frozen parent prefix).
  - `primitives/05_loop_breaker/` (canonical argument fingerprinting, repeated-error detection, exponential backoff, budget caps, recovery hints).
  - `primitives/06_permission_sandbox/` (fail-closed pre-tool policy gate, workspace path containment, secret redaction, append-only audit log).
- Added matching `README.zh-CN.md` and bidirectional language switchers to `primitives/01_context_compaction/`, `02_lazy_tool_schema/`, and `03_output_pagination/`.
- Added complete 7-chapter bilingual engineering tutorial series in `docs/en/` and `docs/zh-CN/` with ASCII diagrams, trade-offs tables, Prev/Next navigation, and checklists.
- Extended `fixtures/generate_fixtures.py`, `eval/runner.py`, `eval/report.py` (6-panel 3×2 `ablation_chart.svg`), and `tests/` to cover all 6 primitives.

### Improved & Fixed
- Upgraded EN/ZH READMEs (learning paths, real terminal outputs, FAQ, CI badge, project doc links) and chapters `01`–`07` (mottos, real outputs, 2-minute mini-exercises, late-2026 citation fact-checks), plus `.gitattributes` for accurate Python language detection.
- Auto-generated missing deterministic fixtures in `eval/runner.py` and `tests/conftest.py` and gitignored generated fixture blobs so fresh-clone `pytest` and tutorial one-liners work out of the box without dirtying `git status`.
- Fixed primitive `02` and `04` README usage signatures, Chapter `02`/`04`/`05`/`06` mini-exercise accuracy, Chapter `06` shell AST/`argv` note, and SVG title/legend overlap in `results/ablation_chart.svg`.

## [0.1.0] - 2026-12-23

### Added
- Initial zero-framework Python 3.11+ MVP with primitives `01`–`03`, offline deterministic replay runner, bilingual READMEs, and `pytest` suite.
