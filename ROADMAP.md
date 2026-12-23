# Roadmap

This document tracks planned primitives beyond the `v0.1.0` MVP. None of the items below are implemented yet—no placeholder stubs are shipped.

## Shipped in v0.1.0

- `primitives/01_context_compaction/` — Sliding-window truncation vs. structured, anchor-preserving, cache-friendly compaction with `PreCompact` hook support.
- `primitives/02_lazy_tool_schema/` — Eager full-catalog tool schema injection vs. deferred tool discovery with append-only, cache-stable schema loading.
- `primitives/03_output_pagination/` — Unbounded raw stdout dumps vs. head/tail preview, spill-to-disk handles, and cursor-based pagination.

## Planned for v0.2.0

### `04_subagent_isolation`
- **Problem:** Exploratory searches and failed debugging branches pollute the main conversation context and inflate KV-cache rebuilds.
- **Ablation plan:** Monolithic single-thread context vs. isolated child-thread execution returning only a bounded structured handoff (`summary`, `files_touched`, `open_errors`, `verification`).
- **Key metrics:** Main-context token growth, handoff recall, cross-turn cache-prefix stability.

### `05_loop_breaker`
- **Problem:** Agents repeat identical failing tool calls or stall in "no-action turns" (observed in late-2026 Scaffold Effect evaluations as a major driver of token waste).
- **Ablation plan:** Unbounded retry loop vs. canonical argument hashing, exponential cooldown, and stagnation detection that forces a strategy pivot or clean stop.
- **Key metrics:** Redundant retry count, no-action turn ratio, wasted tokens before termination.

### `06_permission_sandbox`
- **Problem:** Blanket human approval prompts cause approval fatigue, while missing tool-layer boundaries leave destructive commands and data exfiltration unblocked.
- **Ablation plan:** Unchecked shell execution vs. hook-based pre-tool enforcement (`allow` / `deny` with exit-code-style reason feedback), working-directory write isolation, and explicit domain allowlists.
- **Key metrics:** Blocked unsafe actions, false-positive blocks on benign commands, prompt-interruption count.
