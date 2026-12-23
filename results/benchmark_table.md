# Offline Deterministic Replay Benchmark

- **Mode:** `offline_deterministic_replay` (zero API calls, deterministic tokenizer)
- **Timestamp (UTC):** `2026-12-23T11:47:25+00:00`
- **Fixtures:** `refactoring_session.json`, `tool_catalog_40.json`, `build_test_logs.json`

| Primitive | Primary Metric | Naive | Hardened | Change | Secondary Metric (Naive → Hardened) |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **01 Context Compaction** | Anchor recall (constraints + edits + errors) | 10.0% | 100.0% | +90.0 pp | Cache-prefix reuse: 0.9% → 25.6% |
| **02 Lazy Tool Schema** | Cumulative schema tokens (6 turns) | 61,152 | 16,832 | -72.5% | Prefix invalidations: 1 → 0 |
| **03 Output Pagination** | Initial context tokens (2 large logs) | 22,279 | 2,765 | -87.6% | Tail error retained: 0/2 (silent clip) → 2/2 (with handle) |

## Detailed Breakdown

- **01 Context Compaction:** Naive tokens = `968` (constraints `0%`, files `20%`, open errors `0%`, invalidations `19`); Hardened tokens = `1,149` (constraints `100%`, files `100%`, open errors `100%`, invalidations `0`, `PreCompact` hook fired `13x`).
- **02 Lazy Tool Schema:** 40-tool catalog + 1 mid-session dynamic tool (`sec_scan_secrets`). Naive loaded `41` tools every turn; Hardened loaded `11.0` avg tools/turn (cache-prefix reuse `83.1%` → `75.2%`).
- **03 Output Pagination:** Raw logs totaled `58,493` bytes (`757` lines). Hardened emitted `7,115` preview bytes with `2` spill-to-disk handles; paginated cursor read located `2/2` buried middle needles.

> Note: All numbers above are measured directly by running `make bench` against checked-in deterministic fixtures. No live LLM accuracy or latency claims are implied.
