"""Keep the release packages, locks and installation examples in step.

python3 .github/scripts/version.py set 1.2.3       update them together
python3 .github/scripts/version.py check v1.2.3    check against a release tag
python3 .github/scripts/version.py check           check a branch against itself
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# The rules library and private crates have independent versions.
FILES = [
    ("loxodrome/pyproject.toml", r'^version = "([^"]+)"'),
    ("uv.lock", r'^name = "loxodrome"\nversion = "([^"]+)"'),
    ("page/package.json", r'^  "version": "([^"]+)"'),
    ("loxodrome/README.md", r"\*\*loxodrome ([^*]+)\*\*"),
]
for folder, crate in [("python", "loxodrome-python"), ("loxodrome-rs", "loxodrome-rs")]:
    FILES.extend(
        [
            (f"{folder}/Cargo.toml", r'^version = "([^"]+)"'),
            ("Cargo.lock", rf'^name = "{crate}"\nversion = "([^"]+)"'),
        ]
    )
for readme in ("README.md", "page/README.md", "loxodrome/README.md"):
    FILES.append((readme, r"loxodrome==([^`\s]+)"))
    if readme != "loxodrome/README.md":
        FILES.append((readme, r"@eddieland/loxodrome@([^`\s]+)"))


def main(what: str, version: str) -> None:
    """Validate every edit before writing any file."""
    version = version.removeprefix("v")
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version):
        sys.exit(f"{version!r} is no version such as 1.2.3")
    files: dict[Path, str] = {}
    for name, pattern in FILES:
        file = Path(name)
        if file not in files:
            files[file] = file.read_text(encoding="utf-8")
        text = files[file]
        matches = list(re.finditer(pattern, text, re.MULTILINE))
        if len(matches) != 1:
            sys.exit(f"{name} needs exactly one match for {pattern}")
        found = matches[0]
        if what == "check" and found[1] != version:
            sys.exit(f"{name} has {found[1]} and not {version}")
        files[file] = text[: found.start(1)] + version + text[found.end(1) :]
    if what == "set":
        for file, text in files.items():
            file.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    match sys.argv[1:]:
        case [("set" | "check") as what, version]:
            main(what, version)
        case ["check"]:
            main("check", json.loads(Path("page/package.json").read_text())["version"])
        case _:
            sys.exit(__doc__)
