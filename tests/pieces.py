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
    budget = Pieces(
        layout.read_text(), [(root / f"{name}.ts.wasm").read_bytes() for name in ("post_fills", "post_passage")]
    )
    map_text = json.dumps(
        {
            "crs": "OGC:CRS84",
            "post": [
                {"id": "slow", "geometry": [-1, 0], "age_group": "toddlers"},
                {"id": "fine", "geometry": [1, 0], "age_group": None},
            ],
            "net": [],
            "slide": [],
        }
    )
    two = budget.cut(map_text, [[0], []])
    receipts = [budget.work(piece, rows) for piece, rows in zip(two["plan"]["pieces"], two["rows"])]
    joined = budget.join(two["plan"], receipts)
    assert joined["report"]["stopped"][0]["rule"] == "post.fills"
    assert joined["report"]["findings"] == []
    assert [job["status"] for job in joined["jobs"]] == ["no_verdict", "findings", "passed", "passed"]
    assert joined["jobs"][0]["reason"] == "stopped"
    # The successful piece cannot publish a pass for a rule that stopped elsewhere.
    recording = Pieces(
        layout.read_text(),
        [(root / "post_fills.ts.wasm").read_bytes()],
        files={"post.fills": 'severity="info"\nmax_posts=1\nwhy="Allow one"'},
        record_passes=True,
    )
    cut = recording.cut(map_text, [[0], []])
    receipts = [recording.work(piece, rows) for piece, rows in zip(cut["plan"]["pieces"], cut["rows"])]
    assert any(a["said"] and a["said"]["passed"] == ["post.fills/fine"] for r in receipts for a in r["answers"])
    joined = recording.join(cut["plan"], reversed(receipts))
    assert joined["report"]["stopped"] and joined["report"]["passed"] == []
    assert all(not (job["said"] or {}).get("passed") for job in joined["jobs"])
    with TemporaryDirectory() as temp:
        data = Path(temp) / "map.json"
        profile = Path(temp) / "profile.toml"
        for case in cases:
            profile.write_text(case["profile"])
            paths = [Path(name) for name in case["modules"]]
            record = "passed" in case["report"]
            worker = Pieces(
                layout.read_text(), [p.read_bytes() for p in paths], profile.read_text(), record_passes=record
            )
            cut = worker.cut(case["data"], case["cuts"], owners=case.get("owners"))
            if case.get("owners"):
                assert [p["owner"] for p in cut["plan"]["pieces"]] == [p["owner"] for p in case["plan"]["pieces"]]
                first = next(iter(case["owners"]))
                try:
                    worker.cut(case["data"], case["cuts"], owners={first: (0, len(case["cuts"][1]) + 1)})
                except ValueError as error:
                    assert "outside the cuts" in str(error)
                else:
                    raise AssertionError("accepted an owner outside the cuts")
            assert cut["plan"]["rules"] == case["plan"]["rules"]
            replies = [worker.work(m, rows) for m, rows in zip(cut["plan"]["pieces"], cut["rows"])]
            result = worker.join(cut["plan"], reversed(replies))
            data.write_text(case["data"])
            cmd = subprocess.run(
                [
                    root / "debug/lox-judge",
                    *(["--record-passes"] if record else []),
                    "--profile",
                    profile,
                    layout,
                    data,
                    *paths,
                ],
                capture_output=True,
            )
            whole = json.loads(cmd.stdout)
            assert cmd.returncode == (4 if whole["findings"] else 0)
            assert json.dumps(result["report"]) == json.dumps(whole)
            assert result["report"] == case["report"]
            assert all(a["status"] in {"passed", "findings", "no_verdict"} for a in result["jobs"])
            # Cross the host boundary with the original tickets and encoded rows.
            plan = case["plan"]
            mixed = [worker.work(m, rows) for m, rows in zip(plan["pieces"], case["rows"])]
            assert json.dumps(worker.join(plan, case["replies"])["report"]) == json.dumps(whole)
            for loss in case.get("losses", []):
                left = [r for r in case["rows"][0] if json.loads(r)[1]["id"] not in loss["lost"]]
                native = worker.work(plan["pieces"][0], left)
                assert worker.join(plan, [native]) == worker.join(plan, [loss["receipt"]])
                assert worker.join(plan, [native])["report"] == loss["report"]
            print(json.dumps(mixed))


if __name__ == "__main__":
    run()
