# Contributing

Thank you for your interest in `agent-harness-lab`.

## Principles

1. **Zero framework lock-in:** Keep core primitives in pure Python 3.11+ standard library.
2. **Honest deterministic measurements:** Every offline ablation must run real code against checked-in fixtures in `fixtures/` and report measured counts (tokens, bytes, lines, recall, cache-prefix ratios). Never fabricate LLM scores.
3. **Self-contained primitives:** Each primitive lives under `primitives/<NN_name>/` with `naive.py`, `hardened.py`, `README.md`, and `README.zh-CN.md`.
4. **English code & bilingual docs:** Keep source code, comments, tests, and English documentation in English; keep bilingual parity across `README.zh-CN.md`, `primitives/*/README.zh-CN.md`, and `docs/zh-CN/`.

## Development Checks

```bash
python3 -m py_compile primitives/*.py primitives/*/*.py eval/*.py fixtures/*.py examples/*.py scripts/*.py tests/*.py
ruff check .
ruff format --check .
pytest -q
make bench
make demo
```

When changing a primitive or fixture, regenerate `results/` via `make bench` (and `assets/` via `make assets` if headline metrics change) and commit the updated files.
