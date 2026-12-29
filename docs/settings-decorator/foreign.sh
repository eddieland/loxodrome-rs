#!/usr/bin/env bash
# Build the real park twice, without editing it. Use the checkout's locked dependencies.
set -eu
root=$PWD
work=$(mktemp -d "$root/target/foreign_XXXXXX")
mkdir -p "$work/tests/park/rules" "$work/tests/park/measures"
cp tests/park/{schema.toml,build.rs,lib.rs,say.rs,rules.md,Cargo.toml,kinds.ts} "$work/tests/park"
cp tests/park/measures/park-measures.wasm "$work/tests/park/measures"
cp tests/park/rules/*.rs "$work/tests/park/rules"
cp tests/park/rules/frame_posts.{ts,toml} "$work/tests/park/rules"
cp .rustfmt.toml tsconfig.json "$work"
ln -s "$root"/{typescript,node_modules} "$work"
cp -R "$root"/{schema,rust,engine,digest,loxodrome-rs} "$work"
cd "$work"
# Compile the scratch park alone with the same versions as the checkout.
echo '[workspace]' >Cargo.toml
echo 'members = ["tests/park"]' >>Cargo.toml
echo 'resolver = "3"' >>Cargo.toml
sed -n '/^\[profile.release\]/,$p' "$root/Cargo.toml" >>Cargo.toml
cp "$root/Cargo.lock" .
cargo build --offline --bin park-says
export PATH="$root/target/debug:$PATH"
finish_rust() {
  RULE=frame_posts CARGO_PROFILE_RULE_TRIM_PATHS=all cargo build --offline -q --lib --profile rule --target wasm32-unknown-unknown -p park
  lox-schema finish tests/park/schema.toml "target/$1.json" tests/park/rules/frame_posts.toml target/wasm32-unknown-unknown/rule/park.wasm "target/$2.rs.wasm"
}
build() {
  cargo run --offline -q --bin park-says frame_posts >target/said.json
  finish_rust said "$1"
  lox-schema layout tests/park/schema.toml >target/layout.json
  lox-schema python tests/park/schema.toml >target/kinds.py
  node typescript/build.mjs target/layout.json tests/park tests/park/rules/frame_posts.ts target/frame
  lox-schema fill tests/park/schema.toml target/frame.said.json tests/park/rules/frame_posts.toml >target/filled.json
  lox-compile target/frame.tree.json target/kinds.py target/filled.json "target/$1.ts.wasm"
}
build beside
mv tests/park/rules/frame_posts.toml target/
cp "$root"/docs/settings-decorator/frame_posts.{rs,ts} tests/park/rules/
build inline
# rustc also places the source stamp in a data segment. Erase the two
# settings-only calls for the guest, then build and verify its own stamp.
mv target/inline.rs.wasm target/unprojected.rs.wasm
python3 "$root/docs/settings-decorator/guest.py"
finish_rust guest inline
for lang in rs ts; do
  cmp "target/beside.$lang.wasm" "target/inline.$lang.wasm"
  echo "frame.posts $lang identical"
done
