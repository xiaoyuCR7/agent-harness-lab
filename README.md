English | [简体中文](README.zh-CN.md)

# Agent Harness Lab

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Zero Framework](https://img.shields.io/badge/dependencies-stdlib%20only-blue)
![Offline Reproducible](https://img.shields.io/badge/benchmarks-offline%20deterministic-orange)
[![CI](https://github.com/xiaoyuCR7/agent-harness-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/xiaoyuCR7/agent-harness-lab/actions/workflows/ci.yml)

> **The model is the driver. The harness is the vehicle.**

Zero-framework Python 3.11+ **Agent Harness primitives**, reproducible **offline deterministic replay ablations**, and a **bilingual engineering tutorial series**. Every primitive comes as a readable `naive.py` vs. `hardened.py` pair you can run locally with **zero API keys**.

![Agent Harness Lab v0.2.0 Offline Deterministic Replay Ablations](results/ablation_chart.svg)

## Choose Your Path

| Path | Time | What to Do | Goal |
| :--- | :---: | :--- | :--- |
| **Quick Taste** | 5 min | Run `make bench`, glance at the table below, open `results/ablation_chart.svg` | See the 6 failure modes and measured trade-offs at a glance |
| **Core Mechanics** | 30 min | Read Chapters [01](docs/en/01-architecture-and-mental-model.md)–[03](docs/en/03-context-and-memory-engineering.md) and diff `primitives/01`–`03/{naive,hardened}.py` | Master context compaction, deferred tool loading, and spill-to-disk pagination |
| **Full Engineer Deep Dive** | 2 hrs | Work through Chapters [01](docs/en/01-architecture-and-mental-model.md)–[07](docs/en/07-evaluation-observability-and-ops.md) and complete every **2-Minute Mini-Exercise** | Design isolated subagents, circuit breakers, fail-closed sandboxes, and offline regression gates |

## Quick Start (Zero API Keys)

```bash
git clone https://github.com/xiaoyuCR7/agent-harness-lab.git
cd agent-harness-lab
python3 -m pip install -e ".[dev]"   # optional for bench (stdlib only); installs pytest & ruff for test/lint
make bench                           # regenerate fixtures & results/
make test                            # pytest -q
make lint                            # ruff check .
```

**Actual output from `make bench`:**

```text
python3 fixtures/generate_fixtures.py
python3 -m eval.runner --output-dir results
Wrote ablation reports to results
```

**Actual output from `pytest -q`:**

```text
................                                                         [100%]
16 passed in 0.94s
```

To wire a live LLM provider later, inspect `LiveProviderAdapter` in `eval/metrics.py` (`python3 -m eval.runner --live --model <model-id>`). Offline mode never touches the network.

## Offline Deterministic Replay Results (`v0.2.0`)

Measured directly by `make bench` (`mode: offline_deterministic_replay`) against deterministic fixtures in `fixtures/` (`refactoring_session.json` plus auto-generated fixtures via `fixtures/generate_fixtures.py`). See [`results/benchmark_table.md`](results/benchmark_table.md) and [`results/benchmark_summary.json`](results/benchmark_summary.json).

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

### What Offline Replay Can — and Cannot — Measure

| Can Measure Exactly | Cannot Measure Directly |
| :--- | :--- |
| Deterministic token counts (`estimate_tokens`) | Real provider tokenizer deltas or exact API bills |
| KV-cache prefix reuse ratio & invalidations (`CachePrefixTracker`) | Server-side cache eviction, TTL expiry, or latency jitter |
| Constraint, file-edit, open-error, and skill anchor recall | Whether a live model *obeys* a retained constraint |
| Duplicate fingerprints, backoff schedule, and breaker stops | Whether a live model pivots after a recovery hint |
| Path-boundary blocks, secret redactions, false positives, audit logs | Novel indirect prompt-injection attacks outside the fixture |

## Engineering Tutorial Series (7 Chapters)

| Ch. | Title | One-Line Takeaway | Primitive |
| :---: | :--- | :--- | :--- |
| 01 | [Architecture & Mental Model](docs/en/01-architecture-and-mental-model.md) | Model + Harness is the real unit of evaluation; enforce mechanics in code, not prose. | All (`01`–`06`) |
| 02 | [Tool Design & Schema Loading](docs/en/02-tool-design-and-schema-loading.md) | Freeze a small core tool prefix and discover rare tools on demand to cut context bloat. | [`02`](primitives/02_lazy_tool_schema/) |
| 03 | [Context & Memory Engineering](docs/en/03-context-and-memory-engineering.md) | Preserve anchors across compaction and spill huge logs to disk with head/tail previews. | [`01`](primitives/01_context_compaction/), [`03`](primitives/03_output_pagination/) |
| 04 | [Subagents, Async & Isolation](docs/en/04-subagents-async-and-isolation.md) | Run noisy subtasks in isolated child stacks and return only bounded handoff packets. | [`04`](primitives/04_subagent_isolation/) |
| 05 | [Control Loops, Retries & Budgets](docs/en/05-control-loops-retries-and-budgets.md) | Hash canonical arguments and trip circuit breakers before retries become doom loops. | [`05`](primitives/05_loop_breaker/) |
| 06 | [Security, Permissions & Sandboxing](docs/en/06-security-permissions-and-sandboxing.md) | Default-deny unknown actions, contain paths, redact secrets, and log every decision. | [`06`](primitives/06_permission_sandbox/) |
| 07 | [Evaluation, Observability & Ops](docs/en/07-evaluation-observability-and-ops.md) | Gate harness PRs with offline deterministic replay before spending live API credits. | `eval/runner.py` |

## Glossary & FAQ

- **Why offline deterministic replay instead of live API calls?**  
  Live LLM calls are noisy, expensive, and vary by day. Offline replay isolates the **harness mechanics** with deterministic fixtures so anyone can verify regressions in under a second with zero cost.
- **Do I need Claude, OpenAI, or Gemini API keys?**  
  No. Core primitives use only the Python 3.11+ standard library and never hit the network.
- **How do I plug in my own live model?**  
  Implement `LiveProviderAdapter` in `eval/metrics.py` and run `python3 -m eval.runner --live --model <model-id>`.
- **What is a KV-cache prefix invalidation?**  
  LLM prompt caching reuses attention state only while the *beginning* of consecutive requests is byte-identical. Inserting a timestamp or unsorted tool schema near the top forces the provider to recompute everything after it.
- **What is a no-action turn?**  
  From *The Scaffold Effect in Coding Agents* ([arXiv:2607.22585](https://arxiv.org/abs/2607.22585)), a turn where the agent neither edits a file nor issues a new command — a practical proxy for wasted oversight tax.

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

## Project Docs

[ROADMAP.md](ROADMAP.md) · [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

## License

MIT © 2026 Evan A. Xiong
