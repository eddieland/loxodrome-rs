#!/usr/bin/env bash
# Build in a disposable export, leaving the source repository untouched.
set -euo pipefail
base="$(cd "$(dirname "$0")" && pwd)"
repo="${1:-/workspace/loxodrome-rs}"
rev=5a86cb2db51814e9b8e366da9983015d57dd620a
if [ ! -e "$base/work/src" ]; then
    mkdir -p "$base/work/src"
    git -C "$repo" archive "$rev" | tar -x -C "$base/work/src"
fi
source "$base/env.sh"
if [ ! -x "$CARGO_HOME/bin/rustup" ]; then
    curl -fsSL https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init -o "$W/rustup-init"
    chmod +x "$W/rustup-init"
    "$W/rustup-init" -y --no-modify-path --profile minimal --default-toolchain none
fi
if [ ! -x "$W/checks/bin/ruff" ]; then
    uv pip install --target "$W/checks" mypy==2.5.0 ruff==0.17.8
fi
if ! python -c 'import mpmath, typing_extensions' 2>/dev/null; then
    uv pip install --target "$W/math" mpmath==1.3.0 typing-extensions
fi
npm ci --ignore-scripts --no-audit --no-fund
cargo build --locked -p loxodrome-python -p loxodrome-compiler -p loxodrome-schema -p loxodrome-host
cp target/debug/libloxodrome_python.so loxodrome/src/loxodrome/_loxodrome_rs.so
bash "$NUMBERS/languages.sh"
