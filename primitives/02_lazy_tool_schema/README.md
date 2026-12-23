English | [简体中文](README.zh-CN.md)

# Primitive 02 — Lazy Tool Schema Loading

Compares **eager full-catalog injection** (`naive.py`) against **deferred tool discovery with append-only cache-stable loading** (`hardened.py`).

## Why It Matters

As MCP tool catalogs grow to dozens of tools, serializing every schema at the front of every turn consumes thousands of tokens before the user even asks a question. Worse, adding a tool mid-session in insertion order invalidates the entire KV-cache prefix.

## What `hardened.py` Changes

1. **Frozen prefix tool array:** Only `tool_search` (plus any explicitly pinned core tools) is serialized at the front of the prefix, with canonical sorted JSON keys.
2. **BM25 + regex discovery:** Deferred tools are indexed locally and discovered on demand with bounded `limit` (default `4`).
3. **Append-only schema loading:** Newly discovered definitions are appended to the dynamic conversation layer as `tool_reference` blocks, leaving the front prefix intact even when dynamic tools register mid-session.
4. **Honest trade-off tracking:** Measures cumulative schema tokens *and* per-turn KV-cache prefix reuse ratio so the overhead of deferred discovery is visible alongside the savings.
