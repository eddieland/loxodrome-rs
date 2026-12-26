"""One release version for the public packages, native bindings and lock files.

python .github/scripts/version.py set 1.2.3      write it into all of them
python .github/scripts/version.py check v1.2.3   fail unless all have it
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# Only the release packages share a version. Test crates have their own.
FILES = [
    ("loxodrome/pyproject.toml", r'^version = "([^"]+)"'),
    ("uv.lock", r'^name = "loxodrome"\nversion = "([^"]+)"'),
    ("page/package.json", r'^  "version": "([^"]+)"'),
]
for folder, crate in [("python", "loxodrome-python"), ("loxodrome-rs", "loxodrome-rs")]:
    FILES.extend(
        [
            (f"{folder}/Cargo.toml", r'^version = "([^"]+)"'),
            ("Cargo.lock", rf'^name = "{crate}"\nversion = "([^"]+)"'),
        ]
    )


def main(what: str, version: str) -> int:
    """Write or check it. 0 if all is well."""
    version = version.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit(f"{version!r} is no version such as 1.2.3")
    wrong = 0
    for name, pattern in FILES:
        file = Path(name)
        text = file.read_text(encoding="utf-8")
        found = re.search(pattern, text, re.MULTILINE)
        if not found:
            sys.exit(f"{name} has no line with a version")
        if what == "set":
            file.write_text(text[: found.start(1)] + version + text[found.end(1) :], encoding="utf-8")
        elif found[1] != version:
            print(f"{name} has {found[1]} and not {version}", file=sys.stderr)
            wrong = 1
    return wrong


if __name__ == "__main__":
    match sys.argv[1:]:
        case [("set" | "check") as what, version]:
            sys.exit(main(what, version))
        case _:
            sys.exit(__doc__)
