PYTHON ?= python3

.PHONY: fixtures bench demo assets test lint format compile clean

fixtures:
	$(PYTHON) fixtures/generate_fixtures.py

bench: fixtures
	$(PYTHON) -m eval.runner --output-dir results

demo: fixtures
	$(PYTHON) examples/mini_harness_agent.py --compare

assets:
	$(PYTHON) scripts/generate_assets.py

test: fixtures
	pytest -q

lint:
	ruff check .

format:
	ruff format --check .

compile:
	$(PYTHON) -m py_compile primitives/*.py primitives/*/*.py eval/*.py fixtures/*.py examples/*.py scripts/*.py tests/*.py

clean:
	rm -rf __pycache__ */__pycache__ */*/__pycache__ .pytest_cache .ruff_cache
