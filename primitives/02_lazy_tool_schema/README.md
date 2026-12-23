English | [简体中文](README.zh-CN.md)

# Primitive 02 — Lazy Tool Schema Loading

Compares **eager full-catalog injection** (`naive.py`: `NaiveToolRegistry`) against **deferred tool discovery with append-only cache-stable loading** (`hardened.py`: `HardenedToolRegistry`).

## Why It Matters

As MCP tool catalogs grow to dozens of tools, serializing every schema into the model context on every turn consumes thousands of tokens before the user even asks a question. Worse, adding a tool mid-session in insertion order invalidates the entire KV-cache prefix.

## What `hardened.py` Changes

1. **Frozen prefix tool array:** Only `tool_search` (plus any explicitly pinned core tools) is serialized at the front of the prefix, with canonical sorted JSON keys.
2. **BM25 + regex discovery:** Deferred tools are indexed locally and discovered on demand with bounded `limit` (matching [Anthropic Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool) concepts).
3. **Append-only schema loading:** Newly discovered definitions are appended to the dynamic conversation layer as `tool_reference` blocks, leaving the front prefix intact even when dynamic tools register mid-session.
4. **Honest trade-off tracking:** Reports cumulative schema tokens *and* per-turn KV-cache prefix reuse ratio. Note that in Anthropic's API, `defer_loading: true` keeps deferred schemas out of the *model context window*, not the HTTP request payload.

## Reading the Benchmark Result

Cumulative schema tokens drop **61,152 → 16,832 (-72.5%)** and prefix invalidations drop **1 → 0**. Cache-prefix reuse *ratio* appears lower (**83.1% → 75.2%**) only because `reused / total` divides by a much smaller denominator when the bloated static catalog is removed.

## When NOT to Use

Skip deferred discovery when you have fewer than ~8–10 small tools used on nearly every turn — eager loading avoids the extra discovery round-trip.

## Usage

```python
from primitives import load_primitive

hard_mod = load_primitive("02_lazy_tool_schema", "hardened")
reg = hard_mod.HardenedToolRegistry(tools=catalog, pinned_names={"fs_read_file"}, default_limit=3)
```

---
**Related tutorial:** [02 — Tool Design & Schema Loading](../../docs/en/02-tool-design-and-schema-loading.md) | **Home:** [README](../../README.md)
