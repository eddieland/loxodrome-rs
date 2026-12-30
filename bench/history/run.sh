#!/usr/bin/env bash
# From the checkout after pnpm install. Only run with trusted commits.
set -euo pipefail
root=$PWD
here=$root/bench/history
dest=${1:-$root/target/history}
mkdir -p "$dest/build"
dest=$(realpath "$dest")
export PYO3_PYTHON=$(command -v python3)
export PYTHONDONTWRITEBYTECODE=1
export CARGO_PROFILE_DEV_DEBUG=0
unset CARGO_TARGET_DIR

measure() (
  local engine=$1 park=$2 dir=$dest/$3
  echo "$(date) $engine on $park"
  mkdir "$dir"
  git archive "$engine" -- . ':!tests/park' | tar xm -C "$dir"
  git archive "$park" tests/park | tar xm -C "$dir"
  cd "$dir"
  ln -s "$dest/build" target
  ln -s "$root/node_modules" node_modules
  mkdir -p host/examples
  if [[ "$park" != 121e973 ]]; then
    cp "$here/dangling.json" .
  fi
  # Early hosts did not yet report passes.
  if grep -q '^pub fn report_recording(' host/src/lib.rs; then
    cp "$here/judge.rs" host/examples/history.rs
  else
    sed 's/report_recording/report/g; s/"", true)/"")/' "$here/judge.rs" > host/examples/history.rs
  fi
  cargo build -q --locked -p loxodrome-python -p loxodrome-schema -p loxodrome-compiler
  cargo build -q --locked -p loxodrome-host --example history
  cp target/debug/libloxodrome_python.so loxodrome/src/loxodrome/_loxodrome_rs.so
  PYTHONPATH=.:loxodrome/src python3 "$here/build.py"
)

for commit in 121e973 76193ee 5a7da93 b90bac5 94f80f0 8eed8a8; do
  measure "$commit" "$commit" "$commit"
done
for commit in 121e973 76193ee 5a7da93 b90bac5 94f80f0 8eed8a8; do
  measure f84c645 "$commit" "now-$commit"
done
python3 "$here/compare.py" "$dest"
