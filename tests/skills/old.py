"""Stand in for an old mill checker that accepts one row map."""

import json
import sys
from urllib.parse import quote

rows = json.load(sys.stdin)
findings = []
for row in rows["bin"]:
    depth = row.get("level")
    if depth is None:
        continue
    if depth > (700 if row.get("open_top") else 800):
        findings.append(dict(key="bin.fill/" + quote(row["id"], safe=""), measured=depth, unit="mm"))
print(json.dumps(findings))
