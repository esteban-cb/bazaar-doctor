PYTHON ?= python3
PIP ?= $(PYTHON) -m pip
PYTHONPATH := .

.PHONY: install dev test lint format check scan smoke clean

install:
	$(PIP) install -e .

dev:
	$(PIP) install -e ".[dev]"

test:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check bazaar_doctor tests

format:
	$(PYTHON) -m ruff format bazaar_doctor tests

check: lint test

smoke:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m bazaar_doctor scan --query "crypto news" --limit 3 --concurrency 3

scan:
	PYTHONPATH=$(PYTHONPATH) $(PYTHON) -m bazaar_doctor scan --query "$(QUERY)" --limit $(LIMIT)

clean:
	rm -rf __pycache__ */__pycache__ */*/__pycache__ \
		.pytest_cache .ruff_cache build dist *.egg-info
