"""The version of a release, which stands in two manifests and in the lock files.

python .github/scripts/version.py set 1.2.3      write it into all of them
python .github/scripts/version.py check v1.2.3   fail unless all have it
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

#: Each file, and the line before the version in it: a lock file has many.
FILES = {
    "loxodrome-rs/Cargo.toml": 'name = "loxodrome-rs"\n',
    "loxodrome/pyproject.toml": "",
    "Cargo.lock": 'name = "loxodrome-rs"\n',
    "loxodrome-rs/Cargo.lock": 'name = "loxodrome-rs"\n',
    "loxodrome/uv.lock": 'name = "loxodrome"\n',
    "uv.lock": 'name = "loxodrome"\n',
}


def main(what: str, version: str) -> int:
    """Write or check it. 0 if all is well."""
    version = version.removeprefix("v")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit(f"{version!r} is no version such as 1.2.3")
    wrong = 0
    for name, before in FILES.items():
        file = Path(name)
        text = file.read_text(encoding="utf-8")
        found = re.search(rf'^{re.escape(before)}version = "(.*)"$', text, re.MULTILINE)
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
