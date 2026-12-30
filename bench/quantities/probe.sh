#!/bin/sh
# Run at repository root on Linux, with rustc, the Wasm target, tsc and Node.
set -eu
out=target/quantities
src=bench/quantities
mkdir -p "$out"
rustc --edition 2021 --crate-type cdylib -O "$src/scalar.rs" -o "$out/native.so"
if rustc --edition 2021 --crate-type lib --cfg bad "$src/scalar.rs" -o "$out/bad.rlib" 2>"$out/rust-errors"; then
  exit 1
fi
grep 'expected.*found' "$out/rust-errors"
for mode in raw typed; do
  rustc --edition 2021 --crate-type cdylib -C panic=abort -C strip=symbols -O \
    --target wasm32-unknown-unknown --cfg "$mode" "$src/scalar.rs" -o "$out/$mode.wasm"
done
cmp "$out/raw.wasm" "$out/typed.wasm"
wc -c "$out/typed.wasm"
tsc --ignoreConfig --strict --target es2023 --module commonjs --outDir "$out/js" "$src/scalar.ts"
python "$src/bits.py"
