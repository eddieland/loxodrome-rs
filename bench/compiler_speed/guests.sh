#!/bin/sh
# Build every Rust rule of the park as before (`cargo build`, which also writes an rlib) and as a cdylib alone.
# Judge each map of the park with both sets and compare the reports without the digests of the modules.
set -eu
work=target/speed/guests
mkdir -p $work/before $work/after
cargo run -q --locked -p loxodrome-schema -- layout tests/park/schema.toml > $work/schema.json
for source in tests/park/rules/*.rs; do
  rule=$(basename "$source" .rs)
  cargo run -q --locked --bin park-says "$rule" > $work/said.json
  for way in before after; do
    case $way in before) call='cargo build' only='' ;; *) call='cargo rustc' only='--crate-type cdylib' ;; esac
    start=$(date +%s%N)
    RULE=$rule $call -q --locked --lib --profile rule --target wasm32-unknown-unknown --target-dir $work/$way.target -p park $only
    echo "$way $(( ($(date +%s%N) - start) / 1000000 ))" >> $work/times
    cargo run -q --locked -p loxodrome-schema -- finish tests/park/schema.toml $work/said.json "tests/park/rules/$rule.toml" \
      $work/$way.target/wasm32-unknown-unknown/rule/park.wasm "$work/$way/$rule.wasm"
  done
done
