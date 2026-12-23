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

## Designing Atomic, Idempotent Tools

1. **Sharp, single-purpose contracts:** Prefer `git_diff(target)` and `db_inspect_schema(table)` over a monolithic `run_everything(mode, blob)`.
2. **Structured actionable errors:** Instead of returning `"413 Payload Too Large"`, return `"omitted 600 lines; call read_page(handle_id, cursor) or narrow your query"`.
3. **Explicit idempotency:** Accept idempotency keys on mutating tools so retries after transient timeouts are safe.

## Trade-offs: Eager vs. Deferred Loading

| Dimension | Eager Full Catalog | Deferred (`tool_search`) |
| :--- | :--- | :--- |
| Initial token footprint | High (scales linearly with catalog) | Minimal (only `tool_search` + pinned core) |
| Extra search round-trip | None | One discovery step when a new domain is needed |
| Mid-session server addition | Invalidates static prefix | Zero prefix invalidation (append-only suffix) |
| Cache-prefix reuse ratio | Can appear *higher* (large static blob) | Lower ratio on small turns, far fewer total tokens |

## Reference Primitive

- Runnable comparison: [`primitives/02_lazy_tool_schema/`](../../primitives/02_lazy_tool_schema/) (`naive.py` vs. `hardened.py`).

## Practical Checklist

- [ ] Sort tool JSON keys deterministically (`sort_keys=True`) before serialization.
- [ ] Pin only the 1–3 highest-frequency tools in the frozen prefix alongside `tool_search`.
- [ ] Support both natural-language (`bm25`) and exact (`regex`) discovery with bounded `limit`.
- [ ] Report both **total cumulative schema tokens** and **prefix invalidation count** in benchmarks.

---
**Prev:** [← 01 — Architecture & Mental Model](01-architecture-and-mental-model.md) | **Next:** [03 — Context & Memory Engineering →](03-context-and-memory-engineering.md)
