# Roadmap

## Shipped in v0.1.0

- `primitives/01_context_compaction/` — Sliding-window truncation vs. structured, anchor-preserving, cache-friendly compaction.
- `primitives/02_lazy_tool_schema/` — Eager full-catalog injection vs. deferred BM25/regex tool discovery.
- `primitives/03_output_pagination/` — Unbounded raw stdout vs. head/tail preview, spill-to-disk handles, and cursor pagination.

## Shipped in v0.2.0

- `primitives/04_subagent_isolation/` — Monolithic single-thread context vs. isolated child stacks returning bounded structured handoffs.
- `primitives/05_loop_breaker/` — Blind retry loop vs. canonical fingerprinting, exponential backoff, budget caps, and recovery hints.
- `primitives/06_permission_sandbox/` — Unconstrained shell vs. fail-closed policy gate, path containment, secret redaction, and audit log.
- Full 7-chapter bilingual engineering tutorial series in `docs/en/` and `docs/zh-CN/`.

## Shipped in v0.3.0

- **Integrated 6-primitive agent (`examples/mini_harness_agent.py`)** + colorful side-by-side `make demo` and terminal table output from `make bench`.
- **Zero-dependency live-provider adapter (`eval/metrics.py` `LiveProviderAdapter`)** using stdlib `urllib.request` for OpenAI-compatible, DeepSeek, keyless local Ollama, and Anthropic `/v1/messages`.
- **Honest non-strawman baselines:** Removed `[turns=N]` mutation in `04_subagent_isolation/naive.py`, added deterministic `ThreadPoolExecutor` parallel fan-out, strengthened `06_permission_sandbox/hardened.py` with `shlex` argv allowlisting + shell chaining blocking + explicit OS-sandbox boundary reporting, and diversified `fixtures/refactoring_session.json`.
- **Visual showcase assets (`assets/`):** Panoramic 3-loop `harness_architecture.svg`, split-screen `demo_comparison.gif`, and `1280×640` GitHub `social_preview.png`.
- **Deep-dive bilingual tutorials (250–380 lines per chapter):** Added `edit_file` & Bash trade-offs, 4-layer memory hierarchy, `git worktree` playbook, reset-on-edit + JSONL cassettes, copy-pasteable `PreToolUse`/`BeforeTool` hook + Docker/`bwrap`/Seatbelt recipes, CI regression gate, and runnable 1-line mini-exercises with collapsible `<details>` answers.

## Shipped in v0.3.1

- **Published bilingual documentation site (GitHub Pages + VitePress):** Single-source-of-truth Python staging (`scripts/build_site_content.py`), local EN/ZH-CN full-text search, dark mode, live-synced benchmarks page, and auto-deploy via `.github/workflows/pages.yml` (`https://xiaoyucr7.github.io/agent-harness-lab/`).
- **Security & reliability hardening:** Stateful `LoopBreaker.record_step()` delegation from `MiniHarnessAgent`, contextual `RuntimeError` wrapping in `LiveProviderAdapter`, path-bearing flag & empty-`cat` checks in `PermissionSandbox`, key-preserving `redact_secrets()`, and `41` passing tests.

## Future Ideas (v0.4.0+)

- Interactive trajectory viewer in the docs site.
- Multi-model cross-fit ablation matrix measuring scaffold overhead across heterogeneous model families.
- Community-contributed `recipes/` pack for additional agent runtimes and CI systems.
