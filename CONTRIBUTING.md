# Contributing

Thank you for your interest in `agent-harness-lab`.

## Principles

1. **Zero framework lock-in:** Keep core primitives in pure Python 3.11+ standard library.
2. **Honest deterministic measurements:** Every offline ablation must run real code against checked-in fixtures in `fixtures/` and report measured counts (tokens, bytes, lines, recall, cache-prefix ratios). Never fabricate LLM scores.
3. **Self-contained primitives:** Each primitive lives under `primitives/<NN_name>/` with `naive.py`, `hardened.py`, and a focused `README.md`.
4. **English code & docs:** Keep source code, comments, tests, and English documentation in English; mirror user-facing README updates in `README.zh-CN.md`.

## Development Checks

```bash
python3 -m py_compile primitives/*.py primitives/*/*.py eval/*.py tests/*.py
ruff check .
pytest -q
make bench
```

When changing a primitive or fixture, regenerate `results/` via `make bench` and commit the updated `benchmark_summary.json`, `benchmark_table.md`, and `ablation_chart.svg`.
