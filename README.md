English | [简体中文](README.zh-CN.md)

# Agent Harness Lab

Zero-framework Python 3.11+ primitives and reproducible offline deterministic replay ablations for coding-agent harnesses.

Most coding-agent leaderboards rank models while treating the surrounding harness—context compaction, tool schema loading, output truncation, hooks, and sandboxing—as an invisible constant. **Agent Harness Lab** isolates individual harness primitives into small, readable `naive.py` vs. `hardened.py` pairs and measures concrete differences with zero API keys required.

![Agent Harness Lab v0.1.0 Offline Deterministic Replay Ablations](results/ablation_chart.svg)

## Quick Start

```bash
python3 -m pip install -e ".[dev]"   # optional; core primitives use stdlib only
make bench                           # regenerate results/ with zero API calls
pytest -q                            # run unit + end-to-end tests
ruff check .                         # lint check
```

To wire your own live LLM provider later, inspect `LiveProviderAdapter` in `eval/metrics.py` (`python3 -m eval.runner --live --model <model-id>`). Offline mode never touches the network.

## Offline Deterministic Replay Results (`v0.1.0`)

Measured directly by `make bench` (`mode: offline_deterministic_replay`) against checked-in fixtures in `fixtures/`. See [`results/benchmark_table.md`](results/benchmark_table.md) and [`results/benchmark_summary.json`](results/benchmark_summary.json) for full outputs.

| Primitive | Primary Metric | Naive | Hardened | Change | Secondary Metric (Naive → Hardened) |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **[01 Context Compaction](primitives/01_context_compaction/)** | Anchor recall (constraints + edits + errors) | 10.0% | 100.0% | +90.0 pp | Cache-prefix reuse: 0.9% → 25.6% (`19 → 0` invalidations) |
| **[02 Lazy Tool Schema](primitives/02_lazy_tool_schema/)** | Cumulative schema tokens (6 turns) | 61,152 | 16,832 | -72.5% | Prefix invalidations: `1 → 0` (avg loaded: `41.0 → 11.0` tools) |
| **[03 Output Pagination](primitives/03_output_pagination/)** | Initial context tokens (2 large logs) | 22,279 | 2,765 | -87.6% | Tail error retained: `0/2` (silent clip) → `2/2` (with handle) |

**Honest trade-offs visible in the data:**
- **01 Context Compaction** adds `+181` final tokens (`968 → 1,149`) to retain every constraint, modified file, open unresolved error, and active skill ID—while eliminating all `19` prefix invalidations caused by volatile header metadata.
- **02 Lazy Tool Schema** lowers total schema tokens by `72.5%` and eliminates mid-session prefix invalidation (`1 → 0`). Its *cache-prefix reuse ratio* is `75.2%` vs. Naive's `83.1%` because Naive re-sends a much larger static catalog every turn—illustrating why both total tokens and prefix stability must be measured together.
- **03 Output Pagination** trims initial preview payloads from `58,493` bytes (`757` lines) to `7,115` bytes, preserves `2/2` tail failures that a silent `10 KiB` clip drops, and recovers `2/2` buried middle needles via cursor pagination.

> **Disclaimer:** These figures are **offline deterministic replay metrics** computed by a reproducible Python estimator (`primitives/_common.py`). They do not claim live LLM task pass rates or API billing savings.

## Late-2026 Harness Landscape

Recent research and production harness architectures motivate the patterns implemented in `v0.1.0`:

- **The Scaffold Effect in Coding Agents** ([Vats & Golev, arXiv:2607.22585](https://arxiv.org/abs/2607.22585), submitted Jun 8, 2026; [KDD 2026 Workshop poster](https://kdd-eval-workshop.github.io/agenticai-evaluation-kdd2026/assets/papers/posters/74_The_Scaffold_Effect_in_Codi_Poster.pdf)): Across 300 controlled trials (3 harnesses × 2 models × 50 Terminal-Bench Pro tasks), the authors report a **40× gap in tokens per solved task** while paired within-model pass-rate differences stayed within **0–8 pp**. The paper also cites Terminal-Bench 2.0 (Merrill et al., 2026), where the same model scored 52.1% vs. 57.8% across two harnesses with a **65× input-token gap** (256.9M vs. 3.9M). Harness-specific failure fingerprints replicated across models.

| Harness / Project | Notable Late-2026 Harness Patterns | Verified Reference |
| :--- | :--- | :--- |
| **Claude Code** | Layer-ordered prompt caching, `tool_search` (`bm25` / `regex`) with `defer_loading: true` so mid-session MCP additions keep the prefix intact, 5m vs. 1h cache TTL, and `anthropic/maxResultSizeChars` up to 500k chars on durable MCP outputs. | [Prompt Caching Docs](https://code.claude.com/docs/en/prompt-caching), [Tool Search Docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool) (Dec 2026) |
| **OpenAI Codex CLI** | `AGENTS.md` instruction layer, shell-layer sandbox/approval boundaries (MCP tools enforce their own guardrails), and hardcoded `10 KiB` / `256 lines` head-and-tail tool-output truncation ceiling. | [Truncation Analysis](https://dev.to/gabrielanhaia/tool-result-truncation-the-silent-bug-that-makes-agents-lie-3epe) (May 2026), [Harness Architecture Review](https://priyankavergadia.substack.com/p/the-12-parts-of-a-production-agent) (Dec 2026) |
| **Gemini CLI** | JSON stdin/stdout hook lifecycle with exit-code `2` blocking, dedicated `PreCompress` hook before auto/manual compaction, and a high default truncation ceiling (4M chars reported). | [Hooks Reference](https://geminicli.com/docs/hooks/reference/) (Dec 9, 2026) |
| **DeepSeek Harness (`dsh`)** | Open-source agent harness built on Cordis's "everything is a plugin" architecture for spatiotemporal composability. | [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness) (2026) |
| **Cursor** | Spills oversized MCP tool responses to workspace files and returns a pointer plus explicit `... [truncated]` markers for shortened descriptions. | [Cursor Forum Report](https://forum.cursor.com/t/cursor-truncates-mcp-tool-responses/168384) (Aug 14, 2026) |
| **OpenCode** | Discovers skills in `.opencode/skills/<name>/SKILL.md` and highlights post-compaction skill fade unless active IDs are re-hydrated after compaction nodes. | [Post-Compaction Skills Investigation](https://samsaccone.com/posts/when-memories-fade-skills-after-compaction.html) (Oct 17, 2026) |
| **Pi (`earendil-works/pi`)** | Minimal, extensible coding-agent harness (`pi-agent-core`, `pi-ai`, `pi-coding-agent`) that omits heavy built-ins by default in favor of composable packages. | [earendil-works/pi](https://github.com/earendil-works/pi) (2026) |
| **Hermes Agent** | Provider-agnostic agent harness with compaction watchdogs, persistent state, and held-out permutation-tested self-evolution benchmarks. | [NousResearch/hermes-agent](https://github.com/nousresearch/hermes-agent), [hermes-agent-self-evolution](https://github.com/nousresearch/hermes-agent-self-evolution) (Dec 2026) |

## Repository Layout

```text
primitives/
  01_context_compaction/   # naive.py vs. hardened.py + README.md
  02_lazy_tool_schema/     # naive.py vs. hardened.py + README.md
  03_output_pagination/    # naive.py vs. hardened.py + README.md
eval/                      # runner.py, metrics.py, report.py
fixtures/                  # deterministic JSON fixtures (zero API keys)
results/                   # benchmark_summary.json, benchmark_table.md, ablation_chart.svg
tests/                     # pytest suite
ROADMAP.md                 # planned v0.2.0 primitives (04–06)
```

See [`ROADMAP.md`](ROADMAP.md) for planned `v0.2.0` primitives: `04_subagent_isolation`, `05_loop_breaker`, and `06_permission_sandbox`.

## License

MIT © 2026 Evan A. Xiong
