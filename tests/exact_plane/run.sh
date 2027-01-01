#!/bin/sh
set -eu
if [ "$#" -gt 0 ] && [ "$1" != "--stdin" ]; then exit 2; fi
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git ls-files -z | tar --null -T - -cf - | tar -C "$tmp" -xf -
cp tests/exact_plane/engine.rs "$tmp/engine/src/map/exact_plane.rs"
printf '\n#[cfg(test)] mod exact_plane;\n' >> "$tmp/engine/src/map.rs"
export DRAWINGS="$tmp/drawings.jsonl"
if [ "$#" -eq 0 ]; then
  python3 tests/exact_plane/drawings.py > "$DRAWINGS"
else
  cat > "$DRAWINGS"
fi
cargo test --manifest-path "$tmp/Cargo.toml" --target-dir "$PWD/target" --locked -p loxodrome-engine --features flat-maps --lib map::exact_plane::exact_plane -- --exact --nocapture > "$tmp/log" || { tail "$tmp/log" >&2; exit 1; }
sed -n 's/^ANSWER //p' "$tmp/log"
