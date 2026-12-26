export NUMBERS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export W="$NUMBERS/work"
export CARGO_HOME="$W/cargo" RUSTUP_HOME="$W/rustup" TMPDIR="$W/tmp" npm_config_cache="$W/npm" UV_CACHE_DIR="$W/uv"
export PATH="$CARGO_HOME/bin:$W/src/target/debug:$PATH"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$W/src/loxodrome/src:$W/src:$NUMBERS:$W/math"
mkdir -p "$TMPDIR"
cd "$W/src"
