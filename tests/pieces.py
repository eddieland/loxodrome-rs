"""Exercise the Python host with the modules made by make test-native."""

import json
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules.load import Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map


def run() -> None:
    park = Use(Path("tests/park"))
    root = Path("target")
    layout = root / "park.json"
    cases: list[dict[str, Any]] = json.load(sys.stdin)
    budget = Pieces(
        layout.read_text(), [(root / f"{name}.ts.wasm").read_bytes() for name in ("post_fills", "post_passage")]
    )
    map_text = json.dumps(
        {
            "post": [
                {"id": "slow", "at": [[0, -1]], "age_group": "toddlers"},
                {"id": "fine", "at": [[0, 1]], "age_group": None},
            ],
            "net": [],
            "slide": [],
        }
    )
    two = budget.cut(map_text, [[], [0]])
    receipts = [budget.work(piece, rows) for piece, rows in zip(two["plan"]["pieces"], two["rows"])]
    joined = budget.join(two["plan"], receipts)
    assert joined["report"]["stopped"][0]["rule"] == "post.fills"
    assert joined["report"]["findings"] == []
    assert [job["status"] for job in joined["jobs"]] == ["no_verdict", "findings", "passed", "passed"]
    assert joined["jobs"][0]["reason"] == "stopped"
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
            # Run the Python source too, independently of the compiled modules.
            if len(paths) == 1 and paths[0].name.startswith("chute_steep."):
                with closing(Map.of_rows(park.schema, json.loads(case["data"]))):
                    with closing(Judge(park.schema, park.rule("chute.steep"))) as judge:
                        slope = judge.all().sorted()
                assert slope.findings == whole["findings"]
                assert slope.gaps == whole["gaps"]
            # Cross the host boundary with the original tickets and encoded rows.
            plan = case["plan"]
            mixed = [worker.work(m, rows) for m, rows in zip(plan["pieces"], case["rows"])]
            assert json.dumps(worker.join(plan, case["replies"])["report"]) == json.dumps(whole)
            print(json.dumps(mixed))


if __name__ == "__main__":
    run()
