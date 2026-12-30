#!/bin/sh
# Build one Rust rule of the park in several ways, after a change to its source each time: `guest.sh [RULE] [ROUNDS]`.
# The first way is the Makefile's. Prints seconds, and the size and digest of each finished module.
set -eu
rule=${1:-post_clear} rounds=${2:-3} source=tests/park/rules/${1:-post_clear}.rs
folder=target/speed/guest
mkdir -p $folder && cp $source $folder/kept.rs
trap 'cp $folder/kept.rs $source' EXIT INT TERM
cargo run -q --locked --bin park-says "$rule" > $folder/said.json
settings=tests/park/rules/$rule.toml
way() {
  name=$1 && shift
  for round in $(seq 0 "$rounds"); do
    cp $folder/kept.rs $source && echo "// saved $(date +%s%N)" >> $source
    start=$(date +%s%N)
    RULE=$rule "$@" --locked --profile rule --target wasm32-unknown-unknown --target-dir "target/speed/guest/$name" -p park --lib -q $end
    [ "$round" = 0 ] || echo "$name $(( ($(date +%s%N) - start) / 1000000 )) ms"
  done
  cp $folder/kept.rs $source
  RULE=$rule "$@" --locked --profile rule --target wasm32-unknown-unknown --target-dir "target/speed/guest/$name" -p park --lib -q $end
  cargo run -q --locked -p loxodrome-schema -- finish tests/park/schema.toml $folder/said.json "$settings" \
    "target/speed/guest/$name/wasm32-unknown-unknown/rule/park.wasm" "$folder/$rule.$name.wasm"
  echo "$name $(wc -c < "$folder/$rule.$name.wasm") bytes $(sha256sum < "$folder/$rule.$name.wasm" | cut -c1-12)"
}
end='' way today cargo build
end='--crate-type cdylib' way cdylib cargo rustc
export CARGO_PROFILE_RULE_LTO=off
end='--crate-type cdylib' way cdylib-no-lto cargo rustc
