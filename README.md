English | [简体中文](README.zh-CN.md)

# Agent Harness Lab

Zero-framework Python 3.11+ **Agent Harness primitives**, reproducible **offline deterministic replay ablations**, and a **bilingual production engineering tutorial series**.

Most coding-agent leaderboards rank models while treating the surrounding harness (the code that manages context, tools, retries, sandboxing, and handoffs) as an invisible constant. **Agent Harness Lab** isolates 6 flagship harness primitives into clean `naive.py` vs. `hardened.py` pairs so you can read, run, and compare them locally with **zero API keys**.

![Agent Harness Lab v0.2.0 Offline Deterministic Replay Ablations](results/ablation_chart.svg)

## Quick Start (3 Steps)

1. **Install optional dev tools** (core primitives use the Python 3.11+ standard library only):
   ```bash
   python3 -m pip install -e ".[dev]"
   ```
2. **Generate fixtures and run all 6 ablations** (zero network/API calls):
   ```bash
   make bench
   ```
   This runs `fixtures/generate_fixtures.py` and `python3 -m eval.runner --output-dir results`, updating:
   - `results/benchmark_summary.json` — full structured metrics per primitive
   - `results/benchmark_table.md` — human-readable summary table
   - `results/ablation_chart.svg` — side-by-side Naive vs. Hardened chart
3. **Run tests and linter**:
   ```bash
   make test    # pytest -q (unit + end-to-end checks)
   make lint    # ruff check .
   ```

To wire a live LLM provider later, inspect `LiveProviderAdapter` in `eval/metrics.py` (`python3 -m eval.runner --live --model <model-id>`). Offline mode never touches the network.

## What Offline Deterministic Replay Can — and Cannot — Measure

| Offline Replay **Can** Measure Exactly | Offline Replay **Cannot** Measure |
| :--- | :--- |
| Deterministic token counts (`estimate_tokens` in `primitives/_common.py`) | Real provider tokenizer deltas or exact API billing totals |
| KV-cache prefix reuse ratio and prefix invalidation counts (`CachePrefixTracker`) | Server-side cache eviction, TTL expiry, or latency jitter |
| Constraint, file-edit, open-error, and active-skill anchor recall | Whether a live model *follows* a retained instruction |
| Duplicate call fingerprints, backoff schedule, and breaker stops | Whether a live model pivots gracefully after a recovery hint |
| Path-boundary blocks, secret redactions, false positives, and audit coverage | Novel indirect prompt-injection attacks not in the fixture |

Use offline ablations as a fast, deterministic regression gate **before** spending API credits on live evaluations.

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

### How to Read Two Counter-Intuitive Numbers

- **Why do `01 Context Compaction` final tokens rise slightly (`968 → 1,149`, `+181`)?**  
  Naive sliding-window truncation drops old turns blindly, ending up shorter only because it forgets early rules, modified files, unresolved errors, and active skills (`10.0%` anchor recall). Hardened spends `+181` predictable tokens on a structured `<compaction_checkpoint>` preamble to retain `100.0%` of those anchors while eliminating `19` cache-prefix invalidations.
- **Why does `02 Lazy Tool Schema` cache-prefix reuse *ratio* drop (`83.1% → 75.2%`, `-7.9 pp`)?**  
  Reuse ratio is `reused_prefix_tokens / total_tokens_sent`. Naive re-sends a huge `~10K`-token tool catalog every turn, so a bigger fraction of its inflated total is "reused" — even while it wastes `61,152` schema tokens across 6 turns and suffers `1` prefix invalidation when a tool is added mid-session. Hardened sends only `16,832` total schema tokens (`-72.5%`) with `0` invalidations. Always read reuse ratio **alongside total tokens**.

## Engineering Tutorial Series (7 Chapters)

1. [01 — Architecture & Mental Model](docs/en/01-architecture-and-mental-model.md) — Model vs. Harness, nested loops, the Scaffold Effect, lifecycle hooks, and verified late-2026 landscape.
2. [02 — Tool Design & Schema Loading](docs/en/02-tool-design-and-schema-loading.md) — Atomic tools, idempotency, deferred `tool_search` (and HTTP payload vs. context window nuance), KV-cache trade-offs (Primitive `02`).
3. [03 — Context & Memory Engineering](docs/en/03-context-and-memory-engineering.md) — Token budgeting, anchor-preserving compaction, `PreCompact`/`PreCompress` hooks, spill-to-disk pagination (Primitives `01` & `03`).
4. [04 — Subagents, Async & Isolation](docs/en/04-subagents-async-and-isolation.md) — Isolated child stacks, handoff contracts, parallel fan-out, git worktrees (Primitive `04`).
5. [05 — Control Loops, Retries & Budgets](docs/en/05-control-loops-retries-and-budgets.md) — Canonical fingerprinting, backoff, four-dimensional budgets, replay/resume/fork (Primitive `05`).
6. [06 — Security, Permissions & Sandboxing](docs/en/06-security-permissions-and-sandboxing.md) — Indirect prompt-injection defense, `PreToolUse`/`BeforeTool` gates, path boundaries, secret redaction (Primitive `06`).
7. [07 — Evaluation, Observability & Ops](docs/en/07-evaluation-observability-and-ops.md) — Offline replay, token deduplication, failure taxonomy, pre-launch checklist.

## Late-2026 Harness Landscape (Verified Sources)

- **The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation** ([Naman Vats & Oleg Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585), Jun 8, 2026; [HTML](https://arxiv.org/html/2607.22585v1)): Across **300 trials** (3 harnesses × 2 agentic coding models × 50 Terminal-Bench Pro tasks), **tokens per solved task varied 40×** while paired pass-rate differences stayed within **0–8 pp**. Also cites **Terminal-Bench 2.0** (Merrill et al., 2026), where Claude Opus 4.5 scored **52.1% vs. 57.8% (+5.7 pp)** while consuming **256.9M vs. 3.9M input tokens (65×)**.
- **Reference systems:**
  - [Claude Code Prompt Caching](https://code.claude.com/docs/en/prompt-caching) & [Anthropic Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool) — layer-ordered caching (subscription included usage: 1h TTL; API key/cloud/overage & subagents: 5m default) and `defer_loading: true` (`bm25`/`regex`).
  - [OpenAI Codex CLI truncation (`openai/codex#6426`)](https://github.com/openai/codex/issues/6426) — `256 lines` or `10 KiB` cap (whichever hits first), keeping head 128 + tail 128 lines.
  - [Gemini CLI Hooks](https://geminicli.com/docs/hooks/reference/) (updated Dec 9, 2026) — `BeforeTool`/`AfterTool`, exit code `2` blocking, advisory-only `PreCompress`.
  - [DeepSeek Harness (`dsh`)](https://github.com/deepseek-ai/deepseek-harness) — developer preview (`v0.3.0-rc.x`), TypeScript + Cordis ("Everything is a Plugin").
  - [Cursor MCP response truncation](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384) (Aug 14, 2026) — large MCP responses saved to workspace file with pointer + `... [truncated]` markers.
  - [OpenCode Active Skill Ledger](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html) (Oct 17, 2026) — `<active_skills>` preamble preserved across compaction checkpoints.
  - [Pi (`earendil-works/pi`)](https://github.com/earendil-works/pi) — minimal extensible harness without built-in subagents, plan mode, or permission system (recommends external container/micro-VM isolation).
  - [NousResearch/hermes-agent](https://github.com/nousresearch/hermes-agent) — self-improving agent harness with companion `hermes-agent-self-evolution` toolkit for held-out skill/prompt evolution.

## License

MIT © 2026 Evan A. Xiong
