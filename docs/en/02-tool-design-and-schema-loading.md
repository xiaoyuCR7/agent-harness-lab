English | [简体中文](../zh-CN/02-tool-design-and-schema-loading.md)

# 02 — Tool Design & Schema Loading

> **Motto:** *Keep the prefix tiny and frozen; load rare tools only when asked.*

> **You'll learn:** How to design reliable coding-agent tools (`edit_file` strategies, Bash vs. dedicated tools, self-correcting error messages), how deferred `tool_search` cuts schema tokens by **72.5%** with **0** prefix invalidations, and how to read cache-reuse ratios without getting fooled.  
> **Symptom if skipped:** Every turn pays ~10,000 tokens for unused MCP schemas, fragile line-number edits corrupt files, and connecting one new MCP server mid-session wipes the entire prompt cache.

---

## 1. Tool Design Mechanics for Coding Agents

Schema loading decides *how many* tool definitions reach the model; tool design decides whether the model can **use them accurately on the first try**. Before optimizing token counts, get three core interface choices right.

### 1.1 File Editing: Why Line-Number Patches Lost to Search-and-Replace

The single most called mutating tool in a coding agent is editing an existing file. Four formats dominate:

| Edit Strategy | Token Cost | Failure Mode | Best Fit |
| :--- | :---: | :--- | :--- |
| **Whole-file rewrite** | Very High | Truncates large files, slows TTFB, accidental line drops | Tiny files (`< 120` lines) or new files |
| **Line-number range patch** | Low | Off-by-one errors after prior edits shift line numbers | Rarely optimal alone without fresh line reads |
| **Unique search-and-replace** | Low–Med | Fails cleanly if `old_string` isn't unique (safe!) | Default choice for targeted refactors |
| **Unified diff (`apply_patch`)** | Low | Context-line drift if model guesses surrounding lines | Multi-hunk edits across larger files |

**Rule of thumb:** Always fail loudly when a match is ambiguous (`0` matches or `> 1` matches). Silent "first match wins" edits corrupt files subtly and trigger debugging loops that cost 10× more than a clean retry.

### 1.2 Bash vs. Dedicated Tools

A raw `shell(command)` tool is maximally expressive, yet wrapping the top 5–8 actions in dedicated typed tools (`fs_read_file`, `edit_file`, `grep_text`, `git_diff`, `run_pytest`) buys you three structural advantages:

1. **Cleaner policy gates:** Validating `fs_read_file(path="src/app.py")` is trivial and unambiguous; parsing arbitrary Bash strings requires `shlex`, metacharacter blocking, and OS sandboxing (see [Chapter 06](06-security-permissions-and-sandboxing.md)).
2. **Bounded outputs by default:** Dedicated search/read tools return structured line ranges and pagination cursors instead of 40 KB raw dumps.
3. **Predictable caching & observability:** Logs clearly distinguish `file_edit` events (which reset `LoopBreaker` counters) from read-only inspections.

Keep `shell` as the flexible escape hatch—not the only primitive for routine edits.

### 1.3 Structured, Self-Correcting Error Messages

Models recover rapidly from actionable errors and stall on opaque codes:

```json
// Bad: forces the model to guess what went wrong
{"error": "413 Payload Too Large"}

// Good: states exact cause, constraint, and next valid tool call
{
  "error": "output_truncated",
  "omitted_lines": 388,
  "handle_id": "spill_aef24ec6440d",
  "next_cursor": "MjA",
  "recovery_hint": "Call read_page(handle_id, cursor) or narrow grep scope."
}
```

Similarly, mutating external tools (creating PRs, posting ledger entries, triggering deploys) should accept explicit **idempotency keys** so transient timeout retries never cause duplicate side effects.

---

## 2. The Schema-Bloat Problem & Deferred Discovery

Once an agent connects 30–60 MCP tools (git, filesystem, test runners, linters, DB inspectors, Docker, observability, docs), eager injection dumps the entire JSON catalog into Zone 2 on every single turn:

```text
Naive (Eager Full Catalog — 41 tools = ~10.2K tokens EVERY turn):
  [System Prompt] [Tool 1 .. Tool 40 .. Tool 41*] [User Query]
                                   ^ dynamic MCP register mutates prefix!

Hardened (Frozen Prefix + Deferred Discovery + Append-Only):
  [System Prompt] [tool_search + fs_read_file] | [tool_ref: git_diff ...] [User Query]
  <---------- FROZEN STATIC PREFIX -----------> | <--------- DYNAMIC SUFFIX --------->
```

### Critical API Nuance: What `defer_loading: true` Actually Does

In [Anthropic's Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool) (`tool_search_tool_regex_20251119` and `tool_search_tool_bm25_20251119`):

- `defer_loading: true` keeps deferred schemas out of the **model context window**, *not* out of the HTTP request payload. You still transmit the definitions in the `tools` array.
- Supported scale & defaults: up to **10,000** deferred tools, default search `limit` of `5`, keep **3–5** high-frequency tools non-deferred, at least **one** tool must stay non-deferred, and deferred tools cannot carry `cache_control`.
- OpenAI's Responses API similarly ships `tool_search` with `defer_loading: true` on GPT-5.4+ ([Scalekit, Oct 29, 2026](https://www.scalekit.com/blog/tool-search-ai-agents)).
- In Claude Code, keeping the initial tool list intact under deferred mode ensures mid-session MCP server connects/disconnects do not invalidate the cached prefix ([prompt caching docs](https://code.claude.com/docs/en/prompt-caching)).

---

## 3. Code Walkthrough: `naive.py` vs. `hardened.py`

Compare [`primitives/02_lazy_tool_schema/naive.py`](../../primitives/02_lazy_tool_schema/naive.py) against [`hardened.py`](../../primitives/02_lazy_tool_schema/hardened.py).

### 3.1 Why Insertion Order & Unsorted Keys Break Caching

```python
# naive.py: mutates front-of-prefix list in registration order
def register_dynamic_tool(self, tool: dict[str, Any]) -> None:
    self._tools.append(tool)

def build_turn_payload(self, user_query: str) -> NaiveToolTurn:
    tools_json = json.dumps(self._tools, separators=(",", ":"), ensure_ascii=True)
    return NaiveToolTurn(static_tools_json=tools_json, ...)
```

When `sec_scan_secrets` connects on Turn 4 (`fixtures/tool_catalog_40.json`), `static_tools_json` changes byte length and content, invalidating the prefix cache on Turn 4.

### 3.2 Frozen Prefix + BM25 Index + Append-Only Discovery

```python
# hardened.py: freeze ONLY tool_search + pinned core tools once at __post_init__
pinned = [TOOL_SEARCH_SCHEMA]
for name in sorted(self.pinned_names):
    if name in self._catalog:
        pinned.append(self._catalog[name])
self._frozen_prefix_json = json_dumps_canonical(pinned)


# Dynamic registration updates the search index ONLY — frozen prefix never mutates!
def register_dynamic_tool(self, tool: dict[str, Any]) -> None:
    self._index_tool(tool)
```

During `build_turn_payload(...)`, newly matched schemas are appended in deterministic discovery order inside `dynamic_context`:

```python
append_blocks = [
    {"tool_reference": name, "schema": self._catalog[name]} for name in self._discovered_order
]
append_json = json_dumps_canonical(append_blocks) if append_blocks else ""
dynamic_context = f"{append_json}\n{user_query}" if append_json else user_query
```

### 3.3 Real Serialized Output (Turn 1)

From running `HardenedToolRegistry` against `fixtures/tool_catalog_40.json` (`default_limit=3`, `pinned_names={"fs_read_file"}`):

- **Frozen prefix (`static_tools_json`):** `909` chars (`tool_search` + `fs_read_file`, sorted canonical JSON keys):
```json
[{"description":"Search deferred tools by natural-language query (BM25) or regex pattern.","input_schema":{"properties":{"limit":{"default":5,"type":"integer"},"mode":{"enum":["bm25","regex"],"type":"string"},"query":{"type":"string"}},"required":["query"],"type":"object"},"name":"tool_search"}, ...]
```
- **Turn 1 discovered:** `['git_diff', 'git_status', 'git_blame']` (loaded total: `5` tools vs. `40` naive)
- **Appended dynamic block (`dynamic_context` excerpt):**
```json
[{"schema":{"description":"Execute git operation 'diff' against the local workspace or configured service with structured JSON output.", ...},"tool_reference":"git_diff"}, ...]
```

Total schema tokens on Turn 1 drop from **~10,117** down to **1,187**.

---

## 4. Worked Math: Why Cache-Reuse *Ratio* Drops Even While You Save 72.5%

This is the #1 metric trap engineers misread when evaluating tool search:

| Metric (6 turns, `fixtures/tool_catalog_40.json`) | Naive (Eager) | Hardened (Deferred) | Delta |
| :--- | ---: | ---: | ---: |
| Cumulative schema tokens | **61,152** | **16,832** | **-72.5%** |
| Avg loaded tools / turn | `40.5` | `11.0` | `-29.5` |
| Max loaded tools | `41` | `16` | `-25` |
| Mid-session dynamic tool discovered? | Yes (always loaded) | **Yes** (`sec_scan_secrets`) | — |
| Prefix invalidations | `1` | **`0`** | `-1` |
| Cache-prefix reuse ratio | `83.1%` | `75.2%` | `-7.9 pp` |

Why did Naive score a *higher* reuse ratio (`83.1%` vs. `75.2%`)?

```text
prefix_reuse_ratio = reused_prefix_tokens / total_tokens_sent

Naive:    pays ~10,100 static tokens on Turns 1..6 -> huge numerator AND huge denominator
Hardened: pays  ~1,187 tokens on Turn 1, growing modestly to ~4,200 as tools load
          -> far smaller denominator, so Turn 2-5 discoveries are a larger FRACTION of total
          -> yet total tokens sent drops by 44,320 tokens (-72.5%)!
```

**Iron rule:** Never optimize cache-hit percentage in isolation. Always plot `cached_prefix_tokens`, `uncached_new_tokens`, and `total_tokens_sent` side by side.

---

## 5. Run It Yourself

```bash
python3 -c "from eval.runner import run_lazy_tool_schema_ablation as f; import json; print(json.dumps(f(), indent=2))"
```

**Expected output (excerpt):**

```json
{
  "catalog_size": 41,
  "turns": 6,
  "naive": {
    "cumulative_schema_tokens": 61152,
    "avg_loaded_tools": 40.5,
    "max_loaded_tools": 41,
    "cache_prefix_reuse_ratio": 0.8313,
    "prefix_invalidations": 1
  },
  "hardened": {
    "cumulative_schema_tokens": 16832,
    "avg_loaded_tools": 11.0,
    "max_loaded_tools": 16,
    "dynamic_tool_discovered": true,
    "cache_prefix_reuse_ratio": 0.7523,
    "prefix_invalidations": 0
  }
}
```

---

## 6. Try It Yourself (2-Minute Mini-Exercise)

Compare default `mode="bm25"` (`default_limit=3` used in `eval/runner.py`, class default `4`) against targeted `mode="regex"` with `limit=2` in one copy-pasteable command:

```bash
python3 -c "import json; from fixtures.generate_fixtures import ensure_fixtures; from primitives import load_primitive; ensure_fixtures(); cat=json.load(open('fixtures/tool_catalog_40.json'))['tools']; R=load_primitive('02_lazy_tool_schema','hardened').HardenedToolRegistry; a=R(cat,{'fs_read_file'},default_limit=3).build_turn_payload('check db',search_query='db inspect schema',mode='bm25'); b=R(cat,{'fs_read_file'},default_limit=2).build_turn_payload('check db',search_query=r'^db_',mode='regex',limit=2); print('bm25(3):', a.schema_tokens, a.discovered_this_turn); print('regex(2):', b.schema_tokens, b.discovered_this_turn)"
```

<details>
<summary>Show expected output & takeaway</summary>

```text
bm25(3): 1223 ['db_inspect_schema', 'db_explain_query', 'db_list_tables']
regex(2): 945 ['db_explain_query', 'db_inspect_schema']
```

Switching from `bm25(limit=3)` to `regex(limit=2)` cuts single-turn `schema_tokens` from `1,223` down to `945` (`-22.7%`). Notice that `regex` returns alphabetical matches while `bm25` ranks relevance (`db_inspect_schema` first)—which is why production harnesses expose **both** modes!

</details>

---

## 7. When NOT to Use Deferred Discovery

- **Small catalogs (`<= 8–10` compact tools)** used on almost every turn: eager loading avoids the extra discovery round-trip latency with negligible token cost.
- **Single-turn latency-critical routing** where an extra model turn to call `tool_search` doubles perceived response time.
- **Unindexed vague tool descriptions:** BM25 only works as well as your tool names, descriptions, and parameter docs. Invest in clear descriptions before blaming retrieval.

---

## Reference Primitive

- Runnable comparison: [`primitives/02_lazy_tool_schema/`](../../primitives/02_lazy_tool_schema/) (`NaiveToolRegistry` vs. `HardenedToolRegistry`).

## Takeaway Checklist

- [ ] Prefer unique search-and-replace or `apply_patch` over fragile raw line-number edits.
- [ ] Return structured, actionable recovery hints on tool errors (plus idempotency keys for writes).
- [ ] Sort tool JSON keys deterministically (`sort_keys=True`) before serialization.
- [ ] Pin only `tool_search` plus 3–5 highest-frequency tools in Zone 2.
- [ ] Support both `bm25` (natural language) and `regex` (exact prefix) discovery with bounded `limit`.
- [ ] Always read `cache_prefix_reuse_ratio` **alongside** `cumulative_schema_tokens`.

---
**Prev:** [← 01 — Architecture & Mental Model](01-architecture-and-mental-model.md) | **Next:** [03 — Context & Memory Engineering →](03-context-and-memory-engineering.md)
