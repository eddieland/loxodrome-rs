"""The same walk is a subject and a neighbour, including across a cut."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.keep import open_run, replay
from loxodrome.rules.load import Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map

CRS = "OGC:CRS84"


def _line(name: str, y: int) -> dict[str, Any]:
    return {"id": name, "geometry": [[0, y], [10000, y + 301], [30000, y]]}


def test_width_in_a_window_and_across_a_cut(tmp_path: Path) -> None:
    use = Use(Path("bench/width"))
    rows = {
        "crs": CRS,
        "covers": {"shell": [[-100000, -100000], [100000, -100000], [100000, 100000], [-100000, 100000]]},
        "bank": [_line("L", 0), _line("M", 9000), _line("R", 26000)],
        "walk": [
            {"id": "A", "left": ["L"], "right": ["M"], "beside": ["B"]},
            {"id": "B", "left": ["M"], "right": ["R"], "beside": ["A"]},
        ],
    }
    file = tmp_path / "width.lox"
    with closing(Map.of_rows(use.schema, rows)) as on, closing(Judge(use.schema, use.rule("walk.odd_width"))) as judge:
        a, b = core.subjects(judge.judges)
        expected = judge.all(record_passes=True)
        assert len(expected.findings) == 2
        judge.some([b, a], record_passes=True)
        assert judge.said()[0].findings == expected.findings
        judge.some([a])
        assert judge.said()[0].findings == expected.findings[:1]
        for reader in [a, b]:
            _, reads = judge.again(reader)
            assert len(set(reads)) == 5
        kept = on.keep(file, [judge], record_passes=True)
        assert kept["findings"] == expected.findings
        judge.remember()
        assert judge.all().findings == expected.findings
        judge.lay(file='max_difference_mm = 1500\nwhy = "Wider"\nseverity = "warning"')
        assert len(judge.all(record_passes=True).pass_readings) == 2
        judge.lay()
        on.change({"crs": CRS, "bank": [_line("R", 18000)]})
        assert len(judge.all(record_passes=True).passed or []) == 2
        on.change({"crs": CRS, "removed": ["R"]})
        gaps = judge.all().gaps
        assert [(g["reason"], g["about"]) for g in gaps] == [("outside_coverage", "bank")] * 2

    assert replay(file) == kept
    run = open_run(file)
    worker = Pieces(run.schema, run.modules, record_passes=True)
    cut = worker.cut(json.dumps(rows), [[0], []], owners={"A": [0, 0], "B": [1, 0]})
    plan = cut["plan"]
    assert len(plan["pieces"]) == 2

    def work(manifest: dict[str, Any], data: list[str]) -> dict[str, Any]:
        return Pieces(run.schema, run.modules, record_passes=True).work(manifest, data)

    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(work, plan["pieces"], cut["rows"]))
    joined = worker.join(plan, reversed(replies))["report"]
    for key in ("findings", "gaps", "passed", "stopped"):
        assert joined[key] == kept[key]
