#!/usr/bin/env bash
# The trial is its own import root.
set -euo pipefail
cd "$(dirname "$0")"
for file in ./rules/*.py; do
    make -s try rule="$file" json=1
done
uv run lox check .
uv run mypy --config-file ../../pyproject.toml cases.py plan.py rules/*.py
uv run ruff check --force-exclude *.py rules
cargo build --locked --release --bin lox-judge
uv run --with-requirements requirements.txt pytest -q test_maps.py
uv run --with-requirements requirements.txt python bench.py --check
