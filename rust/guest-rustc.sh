#!/bin/sh
# The directory of the generated kinds includes a hash of the build script
# and its dependencies. Keep the file and line in panic locations.
if [ -n "${CARGO_PRIMARY_PACKAGE:-}" ] && [ -n "${OUT_DIR:-}" ]; then
    set -- "$@" "--remap-path-prefix=$OUT_DIR=/cargo/generated"
fi
exec "$@"
