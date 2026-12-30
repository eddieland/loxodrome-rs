"""A required point asks about an optional neighbour. Works with the original rule API."""

import json
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.ext.tables import Table, open_map
from loxodrome.rules import core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

CRS = "OGC:CRS84"


def _search(root: Path, case: str) -> dict[str, Any]:
    folder = root / f"clearance_{case}"
    rules = folder / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    (folder / "schema.toml").write_text(f"""name = "clearance"
version = 1
crs = "{CRS}"
[kind.Post]
about = "A post."
[kind.Post.geometry]
about = "Its position."
holds = "point"
required = true
[kind.Seat]
about = "A seat."
[kind.Seat.geometry]
about = "Its position when surveyed."
holds = "point"
required = false
""")
    source = rules / "post_room.py"
    source.write_text(f'''from {folder.name}.kinds import Post, Seat
from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule


@rule("post.room", version=1, limit=AtMost("max_seats"), reach=meters(1))
def post_room(post: Post) -> Measured:
    """Count seats within a metre."""
    return Measured(len(near(Seat, post, meters(1))))


A = draw(Post, "A", [(0, 0)])
EXAMPLES = [
    Example("Clear", [A]),
    Example("Occupied", [A, draw(Seat, "B", [(0, 0)])], fails("A", 1, at=(0, 0))),
]
''')
    source.with_suffix(".toml").write_text('severity = "warning"\nmax_seats = 0\nwhy = "Keep clear."\n')
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(root)
        patch.syspath_prepend(root)
        park = Use(folder)
        rule = park.rule("post.room")
        said = folder / "rule.json"
        declaration = json.loads(rule.said(park.schema))
        if case == "legacy":
            # A 0.1.0 example could expect a pass even with an unlocated seat.
            declaration.pop("requires_optional_drawings", None)
            post, seat = declaration["examples"][1]["things"]
            declaration["examples"].append({"name": "No survey", "things": [post, dict(seat, values={})], "expect": []})
        said.write_text(json.dumps(declaration))
        module = root / "post_room.wasm"
        assert core.command("compile", [str(source), str(said), str(module), "1"]) == 0
        layout = park.schema.layout
        if case in ("strict", "recover"):
            data = open_map(
                park.schema,
                post=Table({"id": ["A"], "geometry": [(0, 0)]}, crs=CRS),
                seat=Table({"id": ["Z"], "geometry": [None]}, crs=CRS),
                recover=case == "recover",
            )
        else:
            seat = {"id": "Z", "geometry": None} if case == "null" else {"id": "Z"}
            data = Map.of_rows(park.schema, {"crs": CRS, "post": [{"id": "A", "geometry": [0, 0]}], "seat": [seat]})
        with closing(data), closing(Judge(park.schema, rule)) as judge:
            result = judge.all(record_passes=True)
            run = core.Kept.capture(layout, "", "", True, [(module.name, module.read_bytes(), rule.source, "")], None)
            assert run.snapshot is not None
            # The page takes JSON. Pass the live rows from each table loader.
            return {
                "layout": layout,
                "rows": {"crs": CRS, **json.loads(run.snapshot)["rows"]},
                "native": json.loads(run.output(False)[1]),
                "interpreted": {
                    "gaps": result.gaps,
                    "passed": result.passed,
                    "findings": data.findings + result.findings,
                },
            }


@pytest.mark.parametrize("reader", ["null", "omitted", "strict", "recover", "legacy"])
def test_unlocated_seat_cannot_prove_clearance(tmp_path: Path, reader: str) -> None:
    if reader in ("strict", "recover"):
        pytest.importorskip("numpy")
    case = _search(tmp_path, reader)
    for host in ("interpreted", "native"):
        report = case[host]
        assert report["passed"] == [] and report["findings"] == [], (host, report)
        assert [(g["key"], g["reason"], g["about"]) for g in report["gaps"]] == [
            ("post.room/A", "missing_value", "Z")
        ], (host, report)


if __name__ == "__main__":
    print(json.dumps(_search(Path(sys.argv[1]).resolve(), sys.argv[2])))
