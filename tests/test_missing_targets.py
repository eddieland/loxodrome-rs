"""Use the same small installation for examples, map edits and checked pieces."""

import json
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import Example, core, draw, fails, no_verdict
from loxodrome.rules.load import Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Live, Map

from example.judge import judge

SCHEMA = """
name = "installation"
version = 1
crs = "OGC:CRS84"
[kind.Frame]
about = "A frame."
[kind.Frame.geometry]
holds = "point"
about = "Centre."
[kind.Frame.rank]
holds = "whole number"
about = "Grade of the frame."
[kind.Frame.main]
link = "Post"
about = "Primary support."
[kind.Frame.spare]
link = "Post"
may_be_none = true
about = "Spare support."
[kind.Frame.posts]
links = "Post"
about = "Written entries."
[kind.Frame.braces]
links = "Post"
at_least = 2
about = "At least two braces."
[kind.Post]
about = "A support."
[kind.Post.geometry]
holds = "point"
about = "Foot."
[kind.Post.rank]
holds = "whole number"
about = "Grade of the post."
[kind.Post.frames]
links = "Frame"
reverse = "posts"
about = "Frames naming this post."
[kind.Post.primary]
links = "Frame"
reverse = "main"
about = "Frames relying on this post."
"""

# The ordinary count reads the list. A mixed rule counts entries and uses
# another column of the same row. Each tests every occurrence separately.
PROBES = {
    "frame.main": ("it.main.rank", 1),
    "frame.spare": ("0 if it.spare is None else it.spare.rank", 1),
    "frame.posts": ("len(it.posts)", 1),
    "frame.braces": ("len(it.braces)", 2),
    "frame.mixed": ("it.written(Frame.posts) + it.rank", 2),
    "frame.grade": ("it.rank", 1),
    "frame.each": ("post.rank", 1),
    "post.frames": ("len(it.frames)", 1),
    "post.primary": ("len(it.primary)", 1),
}
Row = dict[str, Any]
P: Row = dict(id="P", rank=1, geometry=[0, 0])
Q: Row = dict(id="Q", rank=2, geometry=[0, 0])
FREE: Row = dict(id="free", rank=1, geometry=[0, 0])
F: Row = dict(id="F", rank=1, geometry=[0, 0], posts=["P", "Q", "P"], braces=["P", "Q", "P"], main="Q", spare="Q")


def installation(folder: Path, schema: str, probes: dict[str, tuple[str, int]]) -> Use:
    rules = folder / "rules"
    rules.mkdir(parents=True)
    (folder / "schema.toml").write_text(schema)
    for name, (expression, limit) in probes.items():
        each = name == "frame.each"
        kind = name.split(".")[0].title()
        path = rules / (name.replace(".", "_") + ".py")
        path.write_text(f'''
from loxodrome.rules import AtMost, Measured, incoming, rule
from {folder.name}.kinds import Frame, Post

@rule("{name}", version=1, limit=AtMost("max_count"){", each=Frame.posts" if each else ""})
def measure(it: {kind}{", post: Post" if each else ""}) -> Measured:
    """Check the installation."""
    return Measured({expression})
''')
        path.with_suffix(".toml").write_text(f'severity="error"\nmax_count={limit}\nwhy="Room on the sheet"')
    return Use(folder)


def example(use: Use, title: str, frames: list[Row], posts: list[Row], *expect: Any) -> Example:
    things = [
        draw(kind, row["id"], [(0, 0)], **{k: v for k, v in row.items() if k not in ("id", "geometry")})
        for kind, table in [(use.schema.module.Frame, frames), (use.schema.module.Post, posts)]
        for row in table
    ]
    return Example(title, things, *expect)


def compile_rules(use: Use) -> list[bytes]:
    modules = []
    for rule in use.rules:
        name = rule.rule.id
        reverse = name.startswith("post.")
        pair = name == "frame.each"
        subject = "P" if reverse else "F/P" if pair else "F"
        limit = PROBES[name][1]
        for n in (1, 2):
            frame = dict(F, main="P", spare="P", rank=n, posts=["P"] * n, braces=["P"] * (n + 1))
            if name == "frame.mixed":
                frame["rank"] = 1
            frames = [frame, dict(frame, id="G")] if reverse and n == 2 else [frame]
            fail = fails(subject, limit + 1, at=(0, 0))
            rule.examples.append(
                example(use, f"Grade {n}", frames, [dict(P, rank=n)], *([fail] * (n if pair else 1) if n == 2 else []))
            )
        if reverse or name == "frame.grade":
            missing = []
        elif name == "frame.mixed":
            missing = [fails("F", 4, at=(0, 0))]
        else:
            missing = [no_verdict("F/Q" if pair else "F", "schema")]
        rule.examples.insert(0, example(use, "Q has no row", [F], [P, FREE], *missing))
        said, wasm = rule.file.with_suffix(".json"), rule.file.with_suffix(".wasm")
        said.write_text(rule.said(use.schema))
        assert core.command("compile", [str(rule.file), str(said), str(wasm)]) == 0
        modules.append(wasm.read_bytes())
    return modules


@pytest.mark.parametrize("required", [False, True])
def test_the_same_links_drawn_loaded_and_repaired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, required: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    schema = SCHEMA.replace("[kind.Frame.posts]", "[kind.Frame.posts]\nrequired = true") if required else SCHEMA
    use = installation(tmp_path / ("supports" if required else "installation"), schema, PROBES)
    modules = compile_rules(use)
    worker = Pieces(use.schema.layout, modules, record_passes=True)

    def compare(frames: list[Row] | None, posts: list[Row] | None, **header: Any) -> Row:
        rows: Row = dict(crs="OGC:CRS84", **header)
        if frames is not None:
            rows["frame"] = frames
        if posts is not None:
            rows["post"] = posts
        expected = judge(use, rows, record_passes=True)
        for rule, module in zip(use.rules, modules, strict=True):
            build = expected["builds"][rule.rule.id]
            del build["source"]
            build["module"] = core.digest(module)
        assert not expected["stopped"]
        cut = worker.cut(json.dumps(rows), [[0], []])
        plan = cut["plan"]
        replies = [worker.work(p, rows) for p, rows in zip(plan["pieces"], cut["rows"], strict=True)]
        assert worker.join(plan, replies)["report"] == expected
        return expected

    missing = {table: sorted(name for name in PROBES if name.startswith(table + ".")) for table in ("frame", "post")}
    assert compare(None, None)["missing_tables"] == missing  # No pieces to deliver.
    assert "missing_tables" not in compare([], [])

    # Missing tables have the same meaning in both directions. A written
    # count needs no destination, and each occurrence keeps its own key.
    absent = compare([F], None)
    reverse = compare(None, [P])
    for report, table in [(absent, "post"), (reverse, "frame")]:
        assert report["missing_tables"] == {table: missing[table]}
        assert report["gaps"]
        assert all(g["reason"] == "missing_table" and g["about"] == table and "cause" not in g for g in report["gaps"])
    assert [g["key"] for g in absent["gaps"]] == [
        "frame.braces/F",
        "frame.each/F/P",
        "frame.each/F/P",
        "frame.each/F/Q",
        "frame.main/F",
        "frame.posts/F",
        "frame.spare/F",
    ]
    assert absent["passed"] == ["frame.grade/F"]
    assert [(f["rule"], f["measured"]) for f in absent["findings"]] == [("frame.mixed", 4)]
    empty = compare([F], [])
    assert all(g["reason"] == "schema" for g in empty["gaps"])
    with closing(Map.of_rows(use.schema, dict(crs="OGC:CRS84", frame=[F]))) as on:
        live = Live(on, use.rules, record_passes=True)
        try:
            for posts, wanted in [([], empty), ([P, Q], compare([F], [P, Q])), (None, absent), ([], empty)]:
                live.change({"crs": "OGC:CRS84", "post": posts})
                outcome = live.outcome()
                assert outcome.findings == wanted["findings"]
                assert outcome.gaps == wanted["gaps"]
                assert outcome.passed == wanted["passed"]
        finally:
            for check in live.judges:
                check.close()

    before = compare([F], [P, FREE])
    issues = [f for f in before["findings"] if f["rule"] == "schema.missing_target"]
    assert [(f["row"], f["subjects"], f["property"]) for f in issues] == [
        (1, ["F"], p) for p in ("braces", "main", "posts", "spare")
    ]
    assert [(g["key"], g["cause"], g["about"]) for g in before["gaps"]] == [
        (f"frame.{name}/F" + ("/Q" if name == "each" else ""), "schema.missing_target/F@" + prop, "Q")
        for name, prop in [
            ("braces", "braces"),
            ("each", "posts"),
            ("main", "main"),
            ("posts", "posts"),
            ("spare", "spare"),
        ]
    ]
    assert before["passed"] == [
        "frame.each/F/P",
        "frame.each/F/P",
        "frame.grade/F",
        "post.frames/P",
        "post.frames/free",
        "post.primary/P",
        "post.primary/free",
    ]
    # The same absent id in a window can be beyond the survey. That
    # changes every read of Q, but neither membership nor a written count.
    shell = [[-5000, -5000], [5000, -5000], [5000, 5000], [-5000, 5000]]
    covers = dict(shell=shell, kinds={"frame": "world"})
    cut = compare([F], [P, FREE], covers=covers)
    assert cut["passed"] == before["passed"]
    assert cut["findings"] == [f for f in before["findings"] if f["rule"] == "frame.mixed"]
    assert [g["key"] for g in cut["gaps"]] == [g["key"] for g in before["gaps"]]
    assert all(g["reason"] == "outside_coverage" and g["about"] == "post" and "cause" not in g for g in cut["gaps"])
    assert compare([F], [P, FREE], covers=dict(shell=shell, kinds={"frame": "world", "post": "world"})) == before
    # An actual rejected target still has its own evidence inside a window.
    rejected = compare([F], [P, FREE, dict(Q, geometry=[0, 91000000000])], covers=covers)
    assert rejected["passed"] == before["passed"]
    assert all(g["cause"] == "schema.geometry/Q@geometry" for g in rejected["gaps"])
    # Inspect the actual keys, causes and row diagnostics in the drawn map too.
    for rule in use.rules:
        with closing(Judge(use.schema, rule)) as check:
            drawn = core.example_open(check.number, 0)
            try:
                assert json.loads(core.validation(""))["findings"] == issues
                result = check.all()
                assert result.findings == [f for f in before["findings"] if f["rule"] == rule.rule.id]
                assert result.gaps == [g for g in before["gaps"] if g["rule"] == rule.rule.id]
            finally:
                core.drop_map(drawn)

    after = compare([F], [P, FREE, Q])
    assert not after["gaps"]
    assert compare([F], [P, FREE, Q], covers=covers) == after
    assert [f["key"] for f in after["findings"]] == [
        "frame.braces/F",
        "frame.each/F/Q",
        "frame.main/F",
        "frame.mixed/F",
        "frame.posts/F",
        "frame.spare/F",
    ]
    with closing(Map.of_rows(use.schema, dict(crs="OGC:CRS84", frame=[F], post=[P, FREE]))) as on:
        live = Live(on, use.rules)
        try:
            edits: list[tuple[Row, Row]] = [({"post": [Q]}, after), ({"removed": ["Q"]}, before)]
            for edit, report in edits:
                live.change({"crs": "OGC:CRS84", **edit})
                assert live.outcome().findings == report["findings"]
                assert live.outcome().gaps == report["gaps"]
        finally:
            for check in live.judges:
                check.close()

    # The list is complete even though Q has no row. P sees both frames,
    # once apiece. Each of the two absent occurrences gets its own gap.
    other = dict(F, id="G", main="P", spare=None, posts=["P", "Q"], braces=["P", "P"])
    repeated = compare([dict(F, posts=["P", "Q", "Q"]), other], [P, FREE])
    assert [(f["key"], f["measured"]) for f in repeated["findings"] if f["rule"] == "post.frames"] == [
        ("post.frames/P", 2)
    ]
    assert [(g["key"], g["cause"]) for g in repeated["gaps"] if g["rule"] == "frame.each"] == [
        ("frame.each/F/Q", "schema.missing_target/F@posts"),
        ("frame.each/F/Q", "schema.missing_target/F@posts"),
        ("frame.each/G/Q", "schema.missing_target/G@posts"),
    ]
    short = compare([dict(F, braces=["P"], spare=None, posts=[])], [P, Q])
    if not required:
        assert [(g["key"], g["reason"]) for g in short["gaps"]] == [("frame.braces/F", "missing_link")]
        assert {"frame.spare/F", "frame.posts/F", "frame.mixed/F"} <= set(short["passed"])
        return

    # Every rule loses this frame, including "each" and the independent grade.
    omitted = compare([{k: v for k, v in F.items() if k != "posts"}], [P, Q])
    for answer in (short, omitted):
        lost = [g for g in answer["gaps"] if g["rule"].startswith("frame.")]
        assert [g["key"] for g in lost] == [name + "/F" for name in missing["frame"]]
        assert all(g["reason"] == "schema" and g["cause"] == "schema.required_link/F@posts" for g in lost)
        assert not any(key.startswith("frame.") for key in answer["passed"])
    assert "post.frames/P" in short["passed"]
    [gap] = [g for g in omitted["gaps"] if g["key"] == "post.frames/P"]
    assert (gap["reason"], gap["about"], gap["cause"]) == ("schema", "F", "schema.required_link/F@posts")


@pytest.fixture(scope="module")
def undrawn(tmp_path_factory: pytest.TempPathFactory) -> Use:
    schema = """
name = "undrawn"
version = 1
crs = "OGC:CRS84"
[kind.Frame]
about = "A frame."
[kind.Frame.rank]
holds = "whole number"
about = "Grade of the frame."
[kind.Frame.posts]
links = "Post"
required = true
about = "Written supports."
[kind.Post]
about = "A support."
[kind.Post.frames]
links = "Frame"
reverse = "posts"
about = "Frames naming this post."
"""
    probes = {"frame.grade": ("it.rank", 1), "post.entries": ("len(incoming(it, Post.frames))", 1)}
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(tmp_path_factory.mktemp("links"))
        return installation(Path("undrawn"), schema, probes)


def test_no_place_does_not_make_a_rejected_frame_judgeable(undrawn: Use) -> None:
    rows = dict(crs="OGC:CRS84", post=[dict(id="P")], frame=[dict(id="F", rank=2), dict(id="G", rank=2, posts=["P"])])
    with (
        closing(Map.of_rows(undrawn.schema, rows)) as on,
        closing(Judge(undrawn.schema, undrawn.rule("frame.grade"))) as grade,
    ):
        [issue] = on.findings
        result = grade.all(record_passes=True)
        [finding], [gap] = result.findings, result.gaps
        assert finding["key"] == "frame.grade/G" and finding["no_place"] is True
        assert finding["at"] is issue["at"] is None and "no_place" not in issue
        assert gap["key"] == "frame.grade/F" and gap["reason"] == "schema"
        assert gap["cause"] == issue["key"] == "schema.required_link/F@posts"
        assert result.passed == []


def test_incoming_from_a_rejected_frame_distinguishes_unknown_and_empty(undrawn: Use) -> None:
    rows = dict(crs="OGC:CRS84", post=[dict(id="P")], frame=[dict(id="F"), dict(id="G", posts=["P", "P"])])
    with (
        closing(Map.of_rows(undrawn.schema, rows)) as on,
        closing(Judge(undrawn.schema, undrawn.rule("post.entries"))) as entries,
    ):
        result = entries.all(record_passes=True)
        assert result.findings == []
        assert result.passed == []
        [gap] = result.gaps
        assert (gap["key"], gap["reason"], gap["about"]) == ("post.entries/P", "schema", "F")
        assert gap["cause"] == on.findings[0]["key"] == "schema.required_link/F@posts"
        on.change({"crs": "OGC:CRS84", "frame": [{"id": "F", "posts": []}]})
        [issue] = on.findings
        assert issue["key"] == gap["cause"] and issue["found"] == []
        result = entries.all(record_passes=True)
        assert result.gaps == []
        assert result.passed == []
        [finding] = result.findings
        assert finding["key"] == "post.entries/P" and finding["measured"] == 2
