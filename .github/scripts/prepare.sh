#!/usr/bin/env bash
# Run once from a clean, up-to-date main. The release itself comes after review and main CI.
set -euo pipefail
if [[ $# != 1 || ! $1 =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
  echo 'Usage: bash .github/scripts/prepare.sh 1.2.3' >&2
  exit 1
fi
version=$1
branch="release/v$version"
git fetch --no-tags origin main
if [[ -n $(git status --porcelain) || $(git rev-parse HEAD) != "$(git rev-parse FETCH_HEAD)" ]]; then
  echo 'Start from a clean checkout of the latest origin/main.' >&2
  exit 1
fi
python3 .github/scripts/version.py check
python3 - "$version" <<'PY'
import json
import sys
from pathlib import Path

current = json.loads(Path("page/package.json").read_text())["version"]
if tuple(map(int, sys.argv[1].split("."))) <= tuple(map(int, current.split("."))):
    sys.exit(f"Choose a version greater than {current}")
PY
git switch -c "$branch"
python3 .github/scripts/version.py set "$version"
rustup component add rust-docs
python3 .github/scripts/notices.py
uv lock --check
python3 .github/scripts/version.py check "v$version"
git diff --check
git add -- Cargo.lock uv.lock python/Cargo.toml loxodrome-rs/Cargo.toml \
  loxodrome/pyproject.toml page/package.json README.md loxodrome/README.md page/README.md loxodrome/THIRD_PARTY.txt
git commit -m "Prepare loxodrome $version" -m "Keep the packages and installation examples on the same release."
git push origin "HEAD:refs/heads/$branch"
gh pr create --repo eddieland/loxodrome-rs --base main --head "$branch" --fill
