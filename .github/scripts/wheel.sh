#!/usr/bin/env bash
# Run from the checkout, then leave it behind. Only the wheel and the verifier travel.
set -euo pipefail
wheel=$(realpath "$1")
LOX_BUILD_ROOT=$(pwd -P)
export LOX_BUILD_ROOT
shift
for version in "$@"; do
  work=$(mktemp -d)
  cp "$wheel" .github/scripts/wheel.py "$work/"
  (
    cd "$work"
    unset PYTHONPATH VIRTUAL_ENV UV_PROJECT_ENVIRONMENT UV_PYTHON
    mkdir project
    cd project
    # Resolve a single local artifact for the minor version under test.
    uv init --bare --vcs none --python "==$version.*"
    # Resolve the exact version from this file even when an older build is on PyPI.
    name=$(basename "$wheel")
    release=${name#loxodrome-}
    printf '\n[tool.uv.sources]\nloxodrome = { path = "../%s" }\n' "$name" >>pyproject.toml
    # A missing platform wheel for a dependency must fail the release here.
    uv add --no-build --python "$version" "loxodrome==${release%%-*}"
    .venv/bin/python -I ../wheel.py "$version"
    cmp "$wheel" "../$name"
  )
done
