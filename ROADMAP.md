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

## Future Ideas (v0.3.0+)

- Optional live-provider benchmark adapter plugins (OpenAI-compatible / Anthropic-compatible / local Ollama) behind explicit `--live` flags.
- Interactive trajectory inspector for replaying recorded session cassettes offline.
- Multi-model cross-fit ablation matrix measuring scaffold overhead across heterogeneous model families.
