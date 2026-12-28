"""Check local page links after all workspace crates have finished building.

Rustdoc checks Rust names but can leave a cross-crate link unresolved when
both crates build in parallel. The private crates also use relative URLs.
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

workspace = json.loads(subprocess.check_output(["cargo", "metadata", "--locked", "--no-deps", "--format-version=1"]))
root = Path(workspace["target_directory"]) / "doc"
wrong = set()
for package in workspace["packages"]:
    for target in package["targets"]:
        if not target["doc"] or not {"lib", "rlib", "cdylib"}.intersection(target["kind"]):
            continue
        folder = root / target["name"]
        if not (folder / "index.html").is_file():
            wrong.add(f"Missing {folder}/index.html")
        for page in folder.rglob("*.html"):
            text = page.read_text(encoding="utf-8")
            for name in re.findall(r"\[<code>([A-Za-z_][\w:]*::[\w:]+)</code>\]", text):
                wrong.add(f"{page.relative_to(root)} left {name} as unlinked text")
            for url in re.findall(r'<a [^>]*href="([^"]+)"', text):
                path = url.partition("#")[0]
                if path.startswith(("https:", "http:", "//")):
                    continue
                if "::" in path or (path.endswith(".html") and not (page.parent / unquote(path)).is_file()):
                    wrong.add(f"{page.relative_to(root)} links to {url}")

if wrong:
    sys.exit("\n".join(sorted(wrong)))
