PYTHON ?= python3

.PHONY: bench test lint format compile clean

bench:
	$(PYTHON) -m eval.runner --output-dir results

test:
	pytest -q

lint:
	ruff check .

format:
	ruff format --check .

compile:
	$(PYTHON) -m py_compile primitives/*.py primitives/*/*.py eval/*.py tests/*.py

clean:
	rm -rf __pycache__ */__pycache__ */*/__pycache__ .pytest_cache .ruff_cache
