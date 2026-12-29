"""Experiment for one Rust declaration. Erase author-only builder calls before stamping the guest."""

import json
import re
import subprocess
from pathlib import Path

source = Path("tests/park/rules/frame_posts.rs")
before = source.read_text()
# Accept just the two literal calls used in the sketch. Keep the body byte for byte.
start = before.index("pub const RULE:")
end = before.index(";\n", start)
declaration = before[start:end]
value = r'\.value\(\d+, "(?:[^"\\]|\\.)*"\)'
severity = r"\.severity\(loxodrome_rules::Severity::(?:Info|Warning|Error)\)"
for pattern in (value, severity):
    declaration, count = re.subn(pattern, "", declaration)
    assert count == 1
source.write_text(before[:start] + declaration + before[end:])
subprocess.run(["rustfmt", "--edition", "2024", source], check=True)

# The normal Rust registry computes the stamp of the actual guest source.
# Require both native declarations to agree on everything except the defaults
# and the source stamp. No module edits, and no stamp from the baseline.
author = json.loads(Path("target/said.json").read_text())
guest = json.loads(subprocess.check_output(["cargo", "run", "--offline", "-q", "--bin", "park-says", "frame_posts"]))
defaults = author.pop("defaults")
assert author.pop("stamp") != guest["stamp"]
assert author == {k: v for k, v in guest.items() if k != "stamp"}
guest["defaults"] = defaults
Path("target/guest.json").write_text(json.dumps(guest))
