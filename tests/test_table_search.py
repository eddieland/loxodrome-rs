"""A required point asks about an optional neighbour. Works with the original rule API."""

import json
import re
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


POINTS = f"""name = "clearance"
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
"""


def _search(root: Path, case: str) -> dict[str, Any]:
    folder = root / f"clearance_{case}"
    rules = folder / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    (folder / "schema.toml").write_text(POINTS)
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


@pytest.fixture(scope="module")
def seat_guide(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp_path = tmp_path_factory.mktemp("guide")
    guide = Path("docs/python/write.md").read_text()
    for name, text in re.findall(r"^`(seats/[^`]+)`\n\n```\w+\n(.*?)```", guide, re.MULTILINE | re.DOTALL):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp_path


@pytest.mark.parametrize("table", [False, True])
def test_missing_support_and_missing_position(seat_guide: Path, monkeypatch: pytest.MonkeyPatch, table: bool) -> None:
    from loxodrome.rules.keep import replay

    monkeypatch.chdir(seat_guide)
    monkeypatch.syspath_prepend(seat_guide)
    park = Use(seat_guide / "seats")
    if table:
        pytest.importorskip("numpy")
        data = open_map(
            park.schema,
            recover=True,
            post=Table({"id": ["P"]}),
            seat=Table(
                {"id": ["A", "B"], "geometry": [(0, 0), None], "posts": [["P"], None]},
                crs=CRS,
                nulls={"posts": "unknown"},
            ),
        )
    else:
        seats = [dict(id="A", geometry=[0, 0], posts=["P"]), dict(id="B")]
        data = Map.of_rows(park.schema, dict(crs=CRS, post=[dict(id="P")], seat=seats))
    saved = seat_guide / f"{table}.lox"
    with closing(data) as on, closing(Judge(park.schema, park.rule("seat.room"))) as judge:
        answer = on.keep(saved, [judge], record_passes=True)
        assert answer["gaps"] == judge.all(record_passes=True).gaps
    assert replay(saved) == answer
    assert not answer["passed"] and not answer["stopped"]
    [issue] = answer["findings"]
    assert issue["key"] == "schema.required_link/B@posts"
    assert [(g["key"], g["reason"], g["about"], g.get("cause")) for g in answer["gaps"]] == [
        ("seat.room/A", "missing_value", "B", None),
        ("seat.room/B", "schema", "B", issue["key"]),
    ]


def _seats(root: Path, search: str, before: bool) -> dict[str, Any]:
    from loxodrome.rules.pieces import Pieces

    folder = root / f"seats_{search}_{int(before)}"
    rules = folder / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    (folder / "schema.toml").write_text(
        POINTS
        + """
[kind.Seat.posts]
links = "Post"
about = "Supports."
[kind.Post.seats]
links = "Seat"
reverse = "posts"
about = "Seats on this post."
[kind.Tag]
about = "A tag."
[kind.Tag.geometry]
holds = "point"
required = true
about = "Its location."
"""
    )
    source = rules / "post_seats.py"
    source.write_text(f'''from {folder.name}.kinds import Post, Seat, Tag
from loxodrome.rules import AtMost, Example, Measured, Place, draw, emit, fails, incoming, meters, {search}, rule

@rule("post.seats", version=1, limit=AtMost("max_tags"), reach=meters(1))
def post_seats(post: Post) -> Measured:
    """Keep tags away from each seat."""
    for seat in incoming(post, Post.seats):
        {"centre = seat.place()" if before else ""}
        emit(seat, lambda: count({"centre" if before else "seat.place()"}))
    return Measured.nothing()

def count(centre: Place) -> Measured:
    tags = {search}(Tag, centre, meters(1))
    {"if tags is None: return Measured(0).so_far()" if search == "near_if_covered" else ""}
    return Measured(len(tags))

P = draw(Post, "P", [(0, 0)])
A = draw(Seat, "A", [(0, 0)], posts=["P"])
EXAMPLES = [
    Example("Clear", [P, A]),
    Example("Tagged", [P, A, draw(Tag, "T", [(0, 0)])], fails("P@A", 1, at=(0, 0))),
]
''')
    source.with_suffix(".toml").write_text('severity = "warning"\nmax_tags = 0\nwhy = "Keep clear."\n')
    rows = json.dumps(
        dict(
            crs=CRS,
            post=[dict(id="P", geometry=[0, 0])],
            tag=[dict(id="T", geometry=[0, 0])],
            seat=[
                dict(id="A", posts=["P"], geometry=[0, 0]),
                dict(id="B", posts=["P"]),
                dict(id="C", posts=["P"], geometry=None),
                dict(id="D", posts=["P"], geometry=[0, 0]),
            ],
        )
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(root)
        patch.syspath_prepend(root)
        use = Use(folder)
        rule = use.rule("post.seats")
        layout = use.schema.layout
        with closing(Map.of_rows(use.schema, rows)), closing(Judge(use.schema, rule)) as judge:
            result = judge.all(record_passes=True)
            expected = dict(findings=result.findings, gaps=result.gaps, passed=result.passed)
            assert [f["key"] for f in result.findings] == ["post.seats/P@A", "post.seats/P@D"]
            assert [(g["key"], g["reason"], g["about"]) for g in result.gaps] == [
                (f"post.seats/P@{who}", "missing_value", who) for who in "BC"
            ]
            assert not result.passed
        modules = []
        declaration = json.loads(rule.said(use.schema))
        for marked in (True, False):
            if not marked:
                declaration.pop("requires_optional_drawings", None)
            said = folder / "rule.json"
            said.write_text(json.dumps(declaration))
            wasm = folder / f"{marked}.wasm"
            assert core.command("compile", [str(source), str(said), str(wasm), "1"]) == 0
            modules.append(str(wasm))
            module = wasm.read_bytes()
            run = core.Kept.capture(layout, "", "", True, [(wasm.name, module, rule.source, "")], rows)
            assert run.replay()[0]
            worker = Pieces(layout, [module], record_passes=True)
            cut = worker.cut(rows, [[0], []])
            replies = [worker.work(piece, data) for piece, data in zip(cut["plan"]["pieces"], cut["rows"])]
            for report in [json.loads(run.output(False)[1]), worker.join(cut["plan"], replies)["report"]]:
                assert not report["stopped"]
                assert {k: report[k] for k in expected} == expected
    return dict(layout=layout, rows=rows, modules=modules, expected=expected)


@pytest.mark.parametrize("search", ["near", "near_if_covered", "near_drawn"])
@pytest.mark.parametrize("before", [False, True])
def test_a_missing_centre_only_blocks_its_emission(tmp_path: Path, search: str, before: bool) -> None:
    _seats(tmp_path, search, before)


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    if sys.argv[2] == "seats":
        print(
            json.dumps(
                [
                    _seats(root, search, before)
                    for search in ("near", "near_if_covered", "near_drawn")
                    for before in (False, True)
                ]
            )
        )
    else:
        print(json.dumps(_search(root, sys.argv[2])))
