English | [简体中文](README.zh-CN.md)

# Agent Harness Lab

Zero-framework Python 3.11+ **Agent Harness primitives**, reproducible **offline deterministic replay ablations**, and a **bilingual production engineering tutorial series**.

Most coding-agent leaderboards rank models while treating the surrounding harness as an invisible constant. **Agent Harness Lab** isolates 6 flagship harness primitives into clean `naive.py` vs. `hardened.py` pairs and measures concrete differences with zero API keys required.

![Agent Harness Lab v0.2.0 Offline Deterministic Replay Ablations](results/ablation_chart.svg)

## Quick Start

```bash
python3 -m pip install -e ".[dev]"   # optional; core primitives use stdlib only
make bench                           # regenerate fixtures & results/ (zero API calls)
make test                            # run unit + end-to-end tests
ruff check .                         # lint check
```

To wire a live LLM provider later, inspect `LiveProviderAdapter` in `eval/metrics.py` (`python3 -m eval.runner --live --model <model-id>`). Offline mode never touches the network.

## Offline Deterministic Replay Results (`v0.2.0`)

Measured directly by `make bench` (`mode: offline_deterministic_replay`) against deterministic fixtures in `fixtures/`. See [`results/benchmark_table.md`](results/benchmark_table.md) and [`results/benchmark_summary.json`](results/benchmark_summary.json).

| Primitive | Primary Metric | Naive | Hardened | Change | Secondary Metric (Naive → Hardened) |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **[01 Context Compaction](primitives/01_context_compaction/)** | Anchor recall (constraints + edits + errors) | 10.0% | 100.0% | +90.0 pp | Prefix reuse: 0.9% → 25.6% (`19 → 0` invalidations) |
| **[02 Lazy Tool Schema](primitives/02_lazy_tool_schema/)** | Cumulative schema tokens (6 turns) | 61,152 | 16,832 | -72.5% | Prefix invalidations: `1 → 0` (avg `40.5 → 11.0` tools) |
| **[03 Output Pagination](primitives/03_output_pagination/)** | Initial context tokens (2 large logs) | 22,279 | 2,765 | -87.6% | Tail error retained: `0/2` (silent clip) → `2/2` (handle) |
| **[04 Subagent Isolation](primitives/04_subagent_isolation/)** | Parent context tokens (3 subtasks) | 5,232 | 638 | -87.8% | Prefix invalidations: `2 → 0` (goals retained: `100%`) |
| **[05 Loop Breaker](primitives/05_loop_breaker/)** | Wasted duplicate calls | 7 | 1 | -85.7% | Wasted tokens: `399 → 57` (breaker stopped: `True`) |
| **[06 Permission Sandbox](primitives/06_permission_sandbox/)** | Unsafe calls blocked | 0/7 | 7/7 | +100.0 pp | False positives: `0/5`; secrets leaked: `1 → 0` |

> **Disclaimer:** These figures are **offline deterministic replay metrics** computed by a reproducible Python estimator (`primitives/_common.py`). They do not claim live LLM task pass rates or API billing savings.

## Engineering Tutorial Series

A 7-chapter practical guide covering every production Agent Harness design dimension:

1. [01 — Architecture & Mental Model](docs/en/01-architecture-and-mental-model.md) — Model vs. Harness, nested loops, Scaffold Effect, lifecycle events, late-2026 landscape.
2. [02 — Tool Design & Schema Loading](docs/en/02-tool-design-and-schema-loading.md) — Atomic tools, structured errors, idempotency, deferred `tool_search`, KV-cache trade-offs (Primitive `02`).
3. [03 — Context & Memory Engineering](docs/en/03-context-and-memory-engineering.md) — Token budgeting, anchor-preserving compaction, `PreCompact` hooks, spill-to-disk pagination (Primitives `01` & `03`).
4. [04 — Subagents, Async & Isolation](docs/en/04-subagents-async-and-isolation.md) — Child context isolation, handoff contracts, parallel fan-out, git worktrees (Primitive `04`).
5. [05 — Control Loops, Retries & Budgets](docs/en/05-control-loops-retries-and-budgets.md) — Doom-loop fingerprinting, backoff, budgets, checkpoints, replay/resume/fork (Primitive `05`).
6. [06 — Security, Permissions & Sandboxing](docs/en/06-security-permissions-and-sandboxing.md) — Prompt-injection defense, `PreToolUse`/`PostToolUse` gates, path boundaries, secret redaction (Primitive `06`).
7. [07 — Evaluation, Observability & Ops](docs/en/07-evaluation-observability-and-ops.md) — Offline cassette replay, token deduplication, failure taxonomy, pre-launch checklist.

## Late-2026 Harness Landscape

- **The Scaffold Effect in Coding Agents** ([Vats & Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585), Jun 8, 2026; [KDD 2026 Workshop poster](https://kdd-eval-workshop.github.io/agenticai-evaluation-kdd2026/assets/papers/posters/74_The_Scaffold_Effect_in_Codi_Poster.pdf)): Across 300 controlled trials (3 harnesses × 2 models × 50 Terminal-Bench Pro tasks), **tokens per solved task varied 40×** while paired pass-rate differences stayed within **0–8 pp**.
- **Reference systems:** [Claude Code](https://code.claude.com/docs/en/prompt-caching) (layer-ordered caching & [tool search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool)), [OpenAI Codex CLI](https://dev.to/gabrielanhaia/tool-result-truncation-the-silent-bug-that-makes-agents-lie-3epe) (`10 KiB` / `256 lines` truncation & shell sandbox), [Gemini CLI](https://geminicli.com/docs/hooks/reference/) (JSON hooks & `PreCompress`), [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness), [Cursor](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384), [OpenCode](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html), [Pi](https://github.com/earendil-works/pi), and [NousResearch/hermes-agent](https://github.com/nousresearch/hermes-agent).

## License

MIT © 2026 Evan A. Xiong
