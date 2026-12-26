"""Exercise the Python host with the modules made by make test-native."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules.pieces import Pieces


def run() -> None:
    root = Path("target")
    layout = root / "park.json"
    cases: list[dict[str, Any]] = json.load(sys.stdin)
    with TemporaryDirectory() as temp:
        data = Path(temp) / "map.json"
        profile = Path(temp) / "profile.toml"
        for case in cases:
            profile.write_text(case["profile"])
            paths = [Path(name) for name in case["modules"]]
            worker = Pieces(layout.read_text(), [p.read_bytes() for p in paths], profile.read_text())
            cut = worker.cut(case["data"], case["cuts"])
            assert cut["plan"]["rules"] == case["plan"]["rules"]
            replies = [worker.work(m, rows) for m, rows in zip(cut["plan"]["pieces"], cut["rows"])]
            result = worker.join(cut["plan"], reversed(replies))
            data.write_text(case["data"])
            whole = json.loads(
                subprocess.check_output([root / "debug/lox-judge", "--profile", profile, layout, data, *paths])
            )
            assert json.dumps(result["report"]) == json.dumps(whole)
            assert result["report"] == case["report"]
            assert all(a["status"] in {"passed", "findings", "no_verdict"} for a in result["jobs"])
            # Cross the host boundary with the original tickets and encoded rows.
            plan = case["plan"]
            mixed = [worker.work(m, rows) for m, rows in zip(plan["pieces"], case["rows"])]
            assert worker.join(plan, case["replies"])["report"] == whole
            print(json.dumps(mixed))


if __name__ == "__main__":
    run()
