English | [简体中文](README.zh-CN.md)

# Agent Harness Lab

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Zero Framework](https://img.shields.io/badge/dependencies-stdlib%20only-blue)
![Offline Reproducible](https://img.shields.io/badge/benchmarks-offline%20deterministic-orange)
[![CI](https://github.com/xiaoyuCR7/agent-harness-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/xiaoyuCR7/agent-harness-lab/actions/workflows/ci.yml)
[![Docs Site](https://img.shields.io/badge/docs-GitHub%20Pages-14b8a6)](https://xiaoyucr7.github.io/agent-harness-lab/)

> **The model is the driver. The harness is the vehicle.**

Zero-framework Python 3.11+ **Agent Harness primitives**, an **integrated 6-primitive mini agent** (`examples/mini_harness_agent.py`), reproducible **offline deterministic replay ablations**, and a **deep-dive bilingual engineering tutorial series** — runnable locally in **1 second with zero API keys**.

📖 **Read online:** [Bilingual Tutorial Site (EN)](https://xiaoyucr7.github.io/agent-harness-lab/) · [简体中文站](https://xiaoyucr7.github.io/agent-harness-lab/zh-CN/) — full-text search, dark mode, sidebar navigation, and one-click language switch.

![Agent Harness Lab — Side-by-side Naive vs Hardened Terminal Demo](assets/demo_comparison.gif)

## Panoramic Architecture (All 6 Primitives)

![Agent Harness Architecture — The Three Nested Loops](assets/harness_architecture.svg)

## Choose Your Path

| Path | Time | What to Do | Goal |
| :--- | :---: | :--- | :--- |
| **Quick Taste** | 2 min | Run `make demo` and `make bench` | Watch all 6 primitives interact and inspect real `<compaction_checkpoint>`, `spill_`, and `[REDACTED_SECRET]` artifacts |
| **Core Mechanics** | 45 min | Read Chapters [01](docs/en/01-architecture-and-mental-model.md)–[03](docs/en/03-context-and-memory-engineering.md) and diff `primitives/01`–`03/{naive,hardened}.py` | Master `edit_file` trade-offs, deferred tool loading, 4-layer memory, and spill-to-disk pagination |
| **Full Engineer Deep Dive** | 2–3 hrs | Work through Chapters [01](docs/en/01-architecture-and-mental-model.md)–[07](docs/en/07-evaluation-observability-and-ops.md) and run every **1-line 2-Minute Mini-Exercise** | Build parallel `git worktree` subagents, reset-on-edit circuit breakers, `shlex`+Docker sandboxes, and CI regression gates |

## Quick Start (Zero API Keys)

```bash
git clone https://github.com/xiaoyuCR7/agent-harness-lab.git
cd agent-harness-lab
python3 -m pip install -e ".[dev]"   # optional for bench/demo (stdlib only); installs pytest & ruff for test/lint
make demo                            # integrated 6-primitive Naive vs. Hardened terminal walkthrough
make bench                           # regenerate fixtures, results/, and print summary table
make test                            # pytest -q
make lint                            # ruff check .
```

**Actual output from `make bench`:**

```text
python3 fixtures/generate_fixtures.py
python3 -m eval.runner --output-dir results
Wrote ablation reports to results

Primitive               Primary Metric            Naive   Hardened      Delta
-----------------------------------------------------------------------------
01 Context Compaction   Anchor recall             10.0%     100.0%   +90.0 pp
02 Lazy Tool Schema     Schema tokens (6t)       61,152     16,832     -72.5%
03 Output Pagination    Initial log tokens       22,279      2,765     -87.6%
04 Subagent Isolation   Parent tokens (3x)        5,232        638     -87.8%
05 Loop Breaker         Wasted dupe calls             7          1     -85.7%
06 Permission Sandbox   Command unsafe blk          0/9        9/9  +100.0 pp

Honest note: 06 command gate leaves 1/1 OS-sandbox-only threat(s) for container isolation.
```

**Actual output from `pytest -q`:**

```text
...........................                                              [100%]
27 passed in 2.18s
```

### Run Live Against Real Models (Zero SDK Dependencies)

`LiveProviderAdapter` in [`eval/metrics.py`](eval/metrics.py) uses stdlib `urllib.request` — plug in OpenAI, DeepSeek, keyless local Ollama, or Anthropic directly:

```bash
# OpenAI-compatible (OpenAI / DeepSeek)
OPENAI_API_KEY=sk-... python3 examples/mini_harness_agent.py --live --model gpt-4.1-mini
DEEPSEEK_API_KEY=sk-... python3 examples/mini_harness_agent.py --live --base-url https://api.deepseek.com/v1 --api-key-env DEEPSEEK_API_KEY --model deepseek-chat

# Local Ollama (no API key required)
python3 examples/mini_harness_agent.py --live --base-url http://localhost:11434/v1 --api-key-env "" --model qwen3:8b

# Anthropic Messages API
ANTHROPIC_API_KEY=sk-ant-... python3 examples/mini_harness_agent.py --live --provider anthropic --api-key-env ANTHROPIC_API_KEY --model claude-sonnet-4-20250514
```

Offline mode (`make bench` / `make demo`) never touches the network.

## Offline Deterministic Replay Results (`v0.3.0`)

Measured directly by `make bench` (`mode: offline_deterministic_replay`) against deterministic fixtures in `fixtures/` (`refactoring_session.json` plus auto-generated fixtures via `fixtures/generate_fixtures.py`). See [`results/benchmark_table.md`](results/benchmark_table.md) and [`results/benchmark_summary.json`](results/benchmark_summary.json).

![Agent Harness Lab v0.3.0 Offline Deterministic Replay Ablations](results/ablation_chart.svg)

| Primitive | Primary Metric | Naive | Hardened | Change | Secondary Metric (Naive → Hardened) |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **[01 Context Compaction](primitives/01_context_compaction/)** | Anchor recall (constraints + edits + errors) | 10.0% | 100.0% | +90.0 pp | Prefix reuse: 1.1% → 33.9% (`19 → 0` invalidations) |
| **[02 Lazy Tool Schema](primitives/02_lazy_tool_schema/)** | Cumulative schema tokens (6 turns) | 61,152 | 16,832 | -72.5% | Prefix invalidations: `1 → 0` (avg `40.5 → 11.0` tools) |
| **[03 Output Pagination](primitives/03_output_pagination/)** | Initial context tokens (2 large logs) | 22,279 | 2,765 | -87.6% | Tail error retained: `0/2` (silent clip) → `2/2` (handle) |
| **[04 Subagent Isolation](primitives/04_subagent_isolation/)** | Parent context tokens (3 subtasks) | 5,232 | 638 | -87.8% | Budget overflows @2,500: `2 → 0` (`40 → 4` msgs) |
| **[05 Loop Breaker](primitives/05_loop_breaker/)** | Wasted duplicate calls | 7 | 1 | -85.7% | Wasted tokens: `399 → 57` (breaker stopped: `True`) |
| **[06 Permission Sandbox](primitives/06_permission_sandbox/)** | Command-layer unsafe blocked | 0/9 | 9/9 | +100.0 pp | False positives: `0/6`; leaks: `1 → 0`; OS-only: `0/1` |

### How to Read Two Counter-Intuitive Numbers & One Honest Limit

- **Why do `01 Context Compaction` final tokens rise slightly (`773 → 954`, `+181`)?**  
  Naive sliding-window truncation drops old turns blindly, ending up shorter only because it forgets early rules, modified files, unresolved errors, and active skills (`10.0%` anchor recall). Hardened spends `+181` predictable tokens on `<compaction_checkpoint>` to retain `100.0%` of those anchors while eliminating `19` cache-prefix invalidations.
- **Why does `02 Lazy Tool Schema` cache-prefix reuse *ratio* drop (`83.1% → 75.2%`, `-7.9 pp`)?**  
  Reuse ratio is `reused_prefix_tokens / total_tokens_sent`. Naive re-sends a bloated `~10K`-token catalog every turn, inflating both numerator and denominator — wasting `61,152` tokens with `1` invalidation. Hardened sends only `16,832` total tokens (`-72.5%`) with `0` invalidations. Always read reuse ratio **alongside total tokens**.
- **Why does `06 Permission Sandbox` report `0/1` OS-only threats caught?**  
  We removed toy self-congratulatory baselines in `v0.3.0`: `04/naive.py` no longer injects a strawman `[turns=N]` counter (`0 → 0` invalidations), and `06` explicitly includes `pytest -q tests/test_untrusted_plugin.py` — an allowlisted command that executes arbitrary repo Python. Policy gates block chaining (`&&`, `$(...)`) and path escapes (`9/9`), while **OS/container isolation** (`Docker --network=none`, `bwrap`) must contain untrusted execution.

### What Offline Replay Can — and Cannot — Measure

| Can Measure Exactly | Cannot Measure Directly |
| :--- | :--- |
| Deterministic token counts (`estimate_tokens`) | Real provider tokenizer deltas or exact API bills |
| KV-cache prefix reuse ratio & invalidations (`CachePrefixTracker`) | Server-side cache eviction, TTL expiry, or latency jitter |
| Constraint, file-edit, open-error, and skill anchor recall | Whether a live model *obeys* a retained constraint |
| Duplicate fingerprints, backoff schedule, breaker stops, edit resets | Whether a live model pivots after a recovery hint |
| Path-boundary blocks, `shlex` chaining blocks, redactions, audit logs | Novel runtime exploits or indirect injections outside fixtures |

## Deep-Dive Engineering Tutorial Series (7 Chapters, EN + ZH-CN)

| Ch. | Title | Key Deep-Dive Additions (`v0.3.0`) | Primitive |
| :---: | :--- | :--- | :--- |
| 01 | [Architecture & Mental Model](docs/en/01-architecture-and-mental-model.md) | 3-loop diagram, KV-cache 4-zone layout, `mini_harness_agent.py` walkthrough, 9-system matrix, decision tree | All (`01`–`06`) |
| 02 | [Tool Design & Schema Loading](docs/en/02-tool-design-and-schema-loading.md) | `edit_file` trade-offs, Bash vs. typed tools, self-correcting errors, real JSON samples, worked cache math | [`02`](primitives/02_lazy_tool_schema/) |
| 03 | [Context & Memory Engineering](docs/en/03-context-and-memory-engineering.md) | 4-layer memory hierarchy, `rg` vs. Vector RAG, real `<compaction_checkpoint>` & `spill_` preview outputs | [`01`](primitives/01_context_compaction/), [`03`](primitives/03_output_pagination/) |
| 04 | [Subagents, Async & Isolation](docs/en/04-subagents-async-and-isolation.md) | Non-strawman comparison, `ThreadPoolExecutor` ordered fan-out, real handoff JSON, `git worktree` playbook | [`04`](primitives/04_subagent_isolation/) |
| 05 | [Control Loops, Retries & Budgets](docs/en/05-control-loops-retries-and-budgets.md) | Canonical hash walkthrough, 4 orthogonal budgets, reset-on-file-edit pattern, JSONL cassette schema | [`05`](primitives/05_loop_breaker/) |
| 06 | [Security, Permissions & Sandboxing](docs/en/06-security-permissions-and-sandboxing.md) | 5-stage `shlex` gate, real audit logs, copy-pasteable `PreToolUse`/`BeforeTool` hook, Docker/`bwrap`/Seatbelt | [`06`](primitives/06_permission_sandbox/) |
| 07 | [Evaluation, Observability & Ops](docs/en/07-evaluation-observability-and-ops.md) | Cache billing math, `pass^k`, JSONL trace schema, copy-pasteable CI gate, live OpenAI/DeepSeek/Ollama guides | `eval/runner.py` |

Every chapter includes a **copy-pasteable 1-line runnable 2-Minute Mini-Exercise** with a collapsible `<details>` solution and real verified output.

## Glossary & FAQ

- **Why offline deterministic replay instead of only live API calls?**  
  Live LLM calls are noisy, expensive, and shift over time. Offline replay isolates **harness mechanics** in under a second with zero cost — then `LiveProviderAdapter` validates real models before release.
- **Do I need Claude, OpenAI, or Gemini API keys?**  
  No. `make bench`, `make demo`, and `make test` use only Python 3.11+ stdlib and never touch the network.
- **What is a KV-cache prefix invalidation?**  
  Prompt caching reuses attention state only while the *beginning* of consecutive requests is byte-identical. Inserting a timestamp or unsorted tool schema near the top forces full recomputation after that point.
- **What is a no-action turn?**  
  From *The Scaffold Effect in Coding Agents* ([arXiv:2607.22585](https://arxiv.org/abs/2607.22585)), a turn where the agent neither edits a file nor issues a new command — a proxy for wasted oversight tax.

## Late-2026 Harness Landscape (Verified Sources)

- **The Scaffold Effect in Coding Agents: Harness Choice as a Hidden Variable in Coding-Agent Evaluation** ([Naman Vats & Oleg Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585), Jun 8, 2026; [HTML](https://arxiv.org/html/2607.22585v1)): Across **300 trials** (3 harnesses × 2 models × 50 Terminal-Bench Pro tasks), **tokens per solved task varied 40×** while paired pass-rate differences stayed within **0–8 pp**. Also cites **Terminal-Bench 2.0** (Merrill et al., 2026): Claude Opus 4.5 scored **52.1% vs. 57.8% (+5.7 pp)** consuming **256.9M vs. 3.9M input tokens (65×)**.
- **Reference systems:**
  - [Claude Code Prompt Caching](https://code.claude.com/docs/en/prompt-caching) & [Anthropic Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool) — layer-ordered caching (subscription included usage: 1h TTL; API/cloud/overage & subagents: 5m default) and `defer_loading: true` (`bm25`/`regex`).
  - [OpenAI Codex CLI truncation (`openai/codex#6426`)](https://github.com/openai/codex/issues/6426) — `256 lines` or `10 KiB` cap (whichever hits first), keeping head 128 + tail 128 lines.
  - [Gemini CLI Hooks](https://geminicli.com/docs/hooks/reference/) (updated Dec 9, 2026) — `BeforeTool`/`AfterTool`, exit code `2` blocking, advisory-only `PreCompress`.
  - [DeepSeek Harness (`dsh`)](https://github.com/deepseek-ai/deepseek-harness) — developer preview (`v0.3.0-rc.x`), TypeScript + Cordis ("Everything is a Plugin").
  - [Cursor MCP response truncation](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384) (Aug 14, 2026) — large MCP responses saved to workspace file with pointer + `... [truncated]` markers.
  - [OpenCode Active Skill Ledger](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html) (Oct 17, 2026) — `<active_skills>` preamble preserved across compaction checkpoints.
  - [Pi (`earendil-works/pi`)](https://github.com/earendil-works/pi) — minimal extensible harness without built-in subagents, plan mode, or permission system (recommends external container/micro-VM isolation).
  - [NousResearch/hermes-agent](https://github.com/nousresearch/hermes-agent) — self-improving agent harness with companion `hermes-agent-self-evolution` toolkit for held-out skill/prompt evolution.

## Project Docs

[ROADMAP.md](ROADMAP.md) · [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · Social preview asset: [`assets/social_preview.png`](assets/social_preview.png)

## License

MIT © 2026 Evan A. Xiong
