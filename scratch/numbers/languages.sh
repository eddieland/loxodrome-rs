set -eu
source "$(dirname "$0")/env.sh"
make -s module rule=example/playground/rules/swing_room.rs
cp target/try/example/playground/swing_room.wasm target/swing.rs.wasm
make -s module rule=example/playground/rules/swing_room.ts
cp target/try/example/playground/swing_room.wasm target/swing.ts.wasm
make -s measures
for name in pit_size net_tested post_near; do
    for lang in rs ts; do
        # Build each module using the Rust and TypeScript recipes in the repo.
        make -s -f Makefile -f "$NUMBERS/extra.mk" number-module NAME="$name" LANG_RULE="$lang"
    done
done
