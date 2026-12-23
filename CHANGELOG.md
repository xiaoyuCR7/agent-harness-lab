# Changelog

All notable changes to this project will be documented in this file.

## [0.3.1] - 2026-12-23

### Added
- Bilingual GitHub Pages documentation site ([EN](https://xiaoyucr7.github.io/agent-harness-lab/) · [简体中文](https://xiaoyucr7.github.io/agent-harness-lab/zh-CN/)) built with VitePress (`website/`), single-source Python staging (`scripts/build_site_content.py`), local full-text search, dark mode, and auto-deploy workflow (`.github/workflows/pages.yml`).
- Stateful `LoopBreaker.record_step()`, `reset_failure_counts()`, and `reset()` API plus `LoopGuardDecision` in `primitives/05_loop_breaker/hardened.py`.

### Fixed
- Delegated `MiniHarnessAgent.check_loop_guard()` and `record_file_edit()` directly to `self.loop_breaker`, enforcing `token_budget` and exponential backoff while keeping edit-triggered failure counter resets.
- Wrapped `URLError`, `TimeoutError`, `OSError`, invalid JSON bodies, empty `"choices": []`, and malformed tool-call JSON arguments in contextual `RuntimeError` inside `LiveProviderAdapter` (`eval/metrics.py`).
- Extended `PermissionSandbox` (`primitives/06_permission_sandbox/hardened.py`) with `_extract_paths_to_check(argv)` to validate path-bearing option flags (`--output=`, `--output-dir`, `--output-file`, `--junitxml`, `-o`, `-C`, etc.) across allowlisted commands and deny empty/missing `cat` paths; hardened `run_live_session()` path checks in `examples/mini_harness_agent.py`.
- Updated `redact_secrets()` to preserve key names, delimiters, and quotes when redacting generic `api_key`/`token`/`secret`/`password` assignments while remaining idempotent on `sk-`/`ghp_`/`AKIA` tokens.
- Standardized mixed-language heading in `README.md` (`EN + ZH-CN`) and expanded the test suite to `41` passing tests (adding `tests/test_site_builder.py` and regression tests for all fixes).

## [0.3.0] - 2026-12-23

### Added
- `examples/mini_harness_agent.py` (`make demo`): end-to-end zero-dependency agent wiring all 6 primitives (including reset-on-file-edit coupling), printing a side-by-side Naive vs. Hardened scorecard and real generated artifacts (`<compaction_checkpoint>`, `spill_<hash>.log`, `subagent_handoff`, breaker hint, `[REDACTED_SECRET]`).
- Real stdlib `urllib.request` implementation of `LiveProviderAdapter` in `eval/metrics.py` supporting OpenAI-compatible APIs (OpenAI, DeepSeek), keyless local Ollama, and Anthropic `/v1/messages`, verified against local `127.0.0.1` HTTP servers in `tests/test_live_adapter.py`.
- `scripts/generate_assets.py` (`make assets`) generating `assets/harness_architecture.svg`, `assets/demo_comparison.gif`, and `assets/social_preview.png` (`1280×640`) directly from `results/benchmark_summary.json`.
- `ThreadPoolExecutor` deterministic `run_subtasks_parallel(...)` fan-out in `primitives/04_subagent_isolation/hardened.py`.
- Instant terminal summary table output in `eval/runner.py` (`make bench`) and CI demo smoke check in `.github/workflows/ci.yml`.

### Improved & Fixed
- Removed strawman `[turns=N]` prefix mutation from `primitives/04_subagent_isolation/naive.py` (`0 → 0` prefix invalidations) and added honest `budget_overflows` and `signal_ratio` metrics.
- Upgraded `primitives/06_permission_sandbox/hardened.py` with shell metacharacter blocking (`&&`, `||`, `;`, `|`, `` ` ``, `$(`, `<`, `>`, `\n`), `shlex.split` argv allowlisting, per-argument path containment for `cat`/`ls`, and honest reporting of OS-sandbox-only threats (`0/1` caught by policy gate alone).
- Replaced copy-pasted grep messages in `fixtures/refactoring_session.json` with 6 distinct realistic billing module scans.
- Expanded all 14 bilingual tutorial chapters (`docs/en/01..07.md`, `docs/zh-CN/01..07.md`) to deep-dive engineering guides with code walkthroughs, real artifacts, production recipes (`git worktree`, `PreToolUse`/`BeforeTool` hook, Docker/`bwrap`/Seatbelt, CI regression gate), and copy-pasteable 1-line exercises with collapsible `<details>` solutions.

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
