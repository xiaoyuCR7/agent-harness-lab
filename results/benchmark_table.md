# Offline Deterministic Replay Benchmark

- **Version:** `0.2.0`
- **Mode:** `offline_deterministic_replay` (zero API calls, deterministic tokenizer)
- **Timestamp (UTC):** `2026-12-23T13:15:34+00:00`
- **Fixtures:** `refactoring_session.json`, `tool_catalog_40.json`, `build_test_logs.json`, `subagent_tasks.json`, `loop_trace.json`, `sandbox_calls.json`

| Primitive | Primary Metric | Naive | Hardened | Change | Secondary Metric (Naive → Hardened) |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **01 Context Compaction** | Anchor recall (constraints + edits + errors) | 10.0% | 100.0% | +90.0 pp | Prefix reuse: 0.9% → 25.6% (`19 → 0` invalidations) |
| **02 Lazy Tool Schema** | Cumulative schema tokens (6 turns) | 61,152 | 16,832 | -72.5% | Prefix invalidations: `1 → 0` (avg `40.5 → 11.0` tools) |
| **03 Output Pagination** | Initial context tokens (2 large logs) | 22,279 | 2,765 | -87.6% | Tail error retained: `0/2` (silent clip) → `2/2` (handle) |
| **04 Subagent Isolation** | Parent context tokens (3 subtasks) | 5,232 | 638 | -87.8% | Prefix invalidations: `2 → 0` (goals retained: `100%`) |
| **05 Loop Breaker** | Wasted duplicate calls | 7 | 1 | -85.7% | Wasted tokens: `399 → 57` (breaker stopped: `True`) |
| **06 Permission Sandbox** | Unsafe calls blocked | 0/7 | 7/7 | +100.0 pp | False positives: `0/5`; secrets leaked: `1 → 0` |

## Honest Trade-offs & Notes

- **01 Context Compaction:** Hardened adds `+181` final tokens (`968 → 1,149`) to retain every constraint, file edit, open error, and active skill while eliminating `19` prefix invalidations.
- **02 Lazy Tool Schema:** Cuts total schema tokens by `72.5%`. Naive shows a higher *cache-prefix reuse ratio* (`83.1%` vs. `75.2%`) only because it re-sends a much larger static blob every turn.
- **03 Output Pagination:** Trims preview bytes from `58,493` to `7,115` with `2` spill-to-disk handles; cursor pagination recovers `2/2` buried middle needles.
- **04 Subagent Isolation:** Keeps all `4,128` raw child exploration tokens out of the parent thread while retaining `100%` of goal/constraint markers and `3` structured handoffs.
- **05 Loop Breaker:** Stops the failing retry loop at call `3` with `2` actionable recovery hints and exponential backoff schedule `[0.5, 1.0]`.
- **06 Permission Sandbox:** Logs `12/12` audit entries, redacts `2` secret occurrences, and produces `0` false positives on allowlisted commands.

> Note: All figures above are measured directly by running `make bench` against deterministic fixtures in `fixtures/` (generated via `fixtures/generate_fixtures.py` plus `refactoring_session.json`). No live LLM accuracy or latency claims are implied.
