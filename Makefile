SHELL := /bin/bash
.DEFAULT_GOAL := help
.PHONY: help install hooks format lint test check check-latest build

help: ## Show available developer commands
	@awk 'BEGIN {FS = ":.*##"} /^[a-zA-Z_-]+:.*##/ {printf "  %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install the supported Python versions and locked developer tools
	uv python install --no-bin 3.11 3.12 3.13 3.14 3.15
	uv sync --locked --python 3.15

hooks: ## Install the prek Git hooks
	uv run --locked prek install

format: ## Fix lint violations and format Python files
	uv run --locked ruff check --fix
	uv run --locked ruff format

lint: ## Check all tracked files and types
	uv run --locked prek run --all-files
	uv run --locked ty check

test: ## Run the current Python suite, optionally with ARGS
	uv run --locked pytest $(ARGS)

check: ## Run the full Python matrix, compatibility checks, coverage, lint and build
	uv run --locked tox run-parallel --parallel-no-spinner

check-latest: ## Check updated dependencies without changing uv.lock
	set -eu; \
	tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	cp -R pyproject.toml uv.lock tox.ini ty.toml README.md LICENSE pytest_fixture_classes tests "$$tmp"; \
	cd "$$tmp"; \
	uv lock --upgrade --python 3.15; \
	uv run --managed-python --python 3.15 --locked tox run-parallel --parallel-no-spinner -e py3.11,py3.12,py3.13,py3.14,py3.15

build: ## Build a source distribution and wheel
	uv build
