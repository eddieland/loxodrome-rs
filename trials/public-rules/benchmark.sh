#!/usr/bin/env bash
# Run check.sh first. Build the standalone timer against this checkout.
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -f timer/Cargo.lock ]]; then
    cp ../../Cargo.lock timer/Cargo.lock
fi
cargo build --release --manifest-path timer/Cargo.toml --target-dir ../../target
export OPENBLAS_NUM_THREADS=1
uv run --with-requirements requirements.txt python bench.py > target/timings.csv
uv run --with-requirements requirements.txt python stress.py > target/chains.csv
printf '%s\n' "See target/timings.csv and target/chains.csv"
