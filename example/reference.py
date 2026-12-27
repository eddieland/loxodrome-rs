"""Compare the park's frame.posts rule with a long-lived Python reference."""

import json
import sys

# Do expensive setup once here. Send any progress messages to stderr.
for line in sys.stdin:
    request = json.loads(line)
    rows = request["map"]
    findings = []
    for frame in rows["slide"] + rows["net"]:
        count = len(frame.get("posts", []))
        if count > 2:
            findings.append({"key": "frame.posts/" + frame["id"], "measured": count})
    print(json.dumps({"id": request["id"], "findings": findings}), flush=True)
