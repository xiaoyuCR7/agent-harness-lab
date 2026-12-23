English | [简体中文](../zh-CN/02-tool-design-and-schema-loading.md)

# 02 — Tool Design & Schema Loading

## Core Problem & Failure Mode

Connecting 30–60 MCP tools eagerly balloons the prompt prefix by thousands of tokens on every turn—even when the user only needs two tools. Inserting new tools mid-session in registration order also breaks KV-cache prefix matching.

## Architecture: Frozen Prefix + Deferred Discovery

```text
Naive (Eager Full Catalog):
  [System Prompt] [Tool 1 .. Tool 40 .. Tool 41*] [User Query]
                                   ^ mutates prefix on add!

Hardened (Deferred + Append-Only):
  [System Prompt] [tool_search + pinned core] | [tool_ref: git_diff] [User Query]
  <---------- FROZEN STATIC PREFIX ----------> | <------ DYNAMIC SUFFIX -------->
```

> **Important API nuance (`defer_loading: true`):** In [Anthropic's Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool) (`tool_search_tool_regex_20251119` and `tool_search_tool_bm25_20251119`), `defer_loading: true` keeps deferred schemas out of the **model context window**, *not* out of the HTTP request payload. You still transmit tool definitions in the `tools` array (up to 10,000 deferred tools; default `limit` is `5`; keep 3–5 frequent tools non-deferred; at least one tool must stay non-deferred; `defer_loading: true` cannot carry `cache_control`). OpenAI's Responses API also provides `tool_search` with `defer_loading: true` on GPT-5.4+ ([Scalekit, Oct 29, 2026](https://www.scalekit.com/blog/tool-search-ai-agents)).

In Claude Code, keeping the initial tool list intact when tools are deferred also ensures mid-session MCP server connects/disconnects do not invalidate the cached prefix ([prompt caching docs](https://code.claude.com/docs/en/prompt-caching)).

## Designing Atomic, Idempotent Tools

1. **Sharp, single-purpose contracts:** Prefer `git_diff(target)` and `db_inspect_schema(table)` over a monolithic `run_everything(mode, blob)`.
2. **Structured actionable errors:** Instead of returning `"413 Payload Too Large"`, return `"omitted 600 lines; call read_page(handle_id, cursor) or narrow your query"`.
3. **Explicit idempotency:** Accept idempotency keys on mutating tools so retries after transient timeouts are safe.

## Trade-offs: Eager vs. Deferred Loading

| Dimension | Eager Full Catalog | Deferred (`tool_search`) |
| :--- | :--- | :--- |
| Model context token footprint | High (scales linearly with catalog) | Minimal (only `tool_search` + pinned core) |
| Extra search round-trip | None | One discovery step when a new domain is needed |
| Mid-session server addition | Invalidates static prefix | Zero prefix invalidation (append-only suffix) |
| Cache-prefix reuse ratio | Can appear *higher* (`83.1%` in our bench) | Slightly lower ratio (`75.2%`), **72.5% fewer total tokens** |

## When NOT to Use Deferred Discovery

Skip `tool_search` when your agent has **fewer than ~8–10 small tools** that are needed on almost every turn: the extra discovery turn adds latency and reasoning overhead with little token savings.

## Reference Primitive

- Runnable comparison: [`primitives/02_lazy_tool_schema/`](../../primitives/02_lazy_tool_schema/) (`NaiveToolRegistry` vs. `HardenedToolRegistry`).

## Practical Checklist

- [ ] Sort tool JSON keys deterministically (`sort_keys=True`) before serialization.
- [ ] Pin only the 3–5 highest-frequency tools in the frozen prefix alongside `tool_search`.
- [ ] Support both natural-language (`bm25`) and exact (`regex`) discovery with bounded `limit`.
- [ ] Report both **total cumulative schema tokens** and **prefix invalidation count** in benchmarks (never reuse ratio alone).

---
**Prev:** [← 01 — Architecture & Mental Model](01-architecture-and-mental-model.md) | **Next:** [03 — Context & Memory Engineering →](03-context-and-memory-engineering.md)
