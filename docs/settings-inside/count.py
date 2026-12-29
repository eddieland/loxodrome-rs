"""Count author settings at the tag. Run with Python 3.11 or newer."""

import subprocess
from collections import Counter
from pathlib import Path

import tomllib

BASE = "9811564"
KEYS = {"severity", "range", "why", "trial", "except", "when", "comparison", "numbers"}
files = set(subprocess.check_output(["git", "ls-tree", "-r", "--name-only", BASE], text=True).splitlines())
counts: Counter[str] = Counter()
for name in sorted(files):
    file = Path(name)
    if file.parent.name != "rules" or file.suffix != ".toml" or str(file.parents[1] / "schema.toml") not in files:
        continue
    if not any(str(file.with_suffix(ext)) in files for ext in (".py", ".ts", ".rs")):
        continue
    raw = subprocess.check_output(["git", "show", BASE + ":" + name], text=True)
    settings = tomllib.loads(raw)
    [limit] = settings.keys() - KEYS
    counts["primary"] += 1
    counts["shared"] += isinstance(settings[limit], str)
    counts.update(settings.keys() & KEYS)
    counts["scalar only"] += not any(isinstance(v, (list, dict)) for v in settings.values())
    counts["no heading"] += not any(line.startswith("[") for line in raw.splitlines())
    counts["no nested table"] += not (settings.keys() & {"numbers", "except"})
print(counts)
