"""Only selected rides should contribute passing comparisons."""

from collections.abc import Iterator
from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules import Measured, SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map

from tests.park.kinds import Post


def test_selected_ride_durations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "fairground"
    rules = folder / "rules"
    rules.mkdir(parents=True)
    (folder / "schema.toml").write_text("""
name = "fairground"
version = 1
crs = "OGC:CRS84"
[kind.Ride]
about = "A ride in the park."
[kind.Ride.geometry]
holds = "point"
required = true
about = "Where visitors board."
[kind.Ride.duration_s]
holds = "whole number"
about = "Duration in seconds."
""")
    (rules / "duration.py").write_text('''
from fairground.kinds import Ride
from loxodrome.rules import AtMost, Measured, rule

@rule("ride.duration", version=1, limit=AtMost("max_duration_s"))
def duration(ride: Ride) -> Measured:
    """Check that the ride fits its slot."""
    return Measured(ride.duration_s).at(ride.place())
''')
    (rules / "duration.toml").write_text('severity="error"\nmax_duration_s=60\nwhy="One minute per slot"')
    use = Use(folder)
    rows = {
        "crs": "OGC:CRS84",
        "ride": [
            dict(id="boats", duration_s=15, geometry=[0, 0]),
            dict(id="swings", duration_s=60, geometry=[10000, 0]),
            dict(id="wheel", duration_s=61, geometry=[20000, 0]),
        ],
    }
    with closing(Map.of_rows(use.schema, rows)), closing(Judge(use.schema, use.rule("ride.duration"))) as judge:
        rides = {core.id_of(n): n for n in core.subjects(judge.judges)}
        boats, swings, wheel = rides["boats"], rides["swings"], rides["wheel"]
        whole = judge.all(record_passes=True)
        assert whole.passed == ["ride.duration/boats", "ride.duration/swings"]
        assert [f["key"] for f in whole.findings] == ["ride.duration/wheel"]

        with pytest.raises(OverflowError):
            judge.some([-1], record_passes=True)
        judge.some([wheel])
        with pytest.raises(OverflowError):
            judge.some([-1])
        with pytest.raises(SchemaError, match="said"):
            judge.all()
        with pytest.raises(SchemaError, match="said"):
            judge.again(swings)
        with pytest.raises(SchemaError, match="said"):
            judge.lay()
        judge.some([wheel])
        pending, dependencies = judge.said()
        assert pending.findings == whole.findings * 2
        assert pending.passed is None and dependencies == []
        assert judge.all().findings == whole.findings

        judge.some(iter([swings]), record_passes=True)
        selected, dependencies = judge.said()
        assert dependencies == []
        assert selected.passed == ["ride.duration/swings"]
        assert not selected.findings and not selected.gaps and not selected.pass_readings

        core.judge_reads(judge.number, 1)
        try:
            ordinary, reads = judge.again(swings)
            assert ordinary.passed is None and not ordinary.findings and reads == [swings]
            judge.some([boats], record_passes=True)
            assert judge.said()[1] == [boats]
            judge.some([wheel])
            assert judge.said()[1] == [wheel]
        finally:
            core.judge_reads(judge.number, 0)

        judge.some([])
        with pytest.raises(SchemaError, match="said"):
            judge.all()
        assert judge.said()[0].passed is None
        judge.some([], record_passes=True)
        assert judge.said()[0].passed == []
        judge.some([swings, wheel], record_passes=True)
        with pytest.raises(OverflowError):
            judge.some([-1], record_passes=True)
        judge.some([boats, swings], record_passes=True)
        with pytest.raises(SchemaError, match="said"):
            judge.some([boats])
        with pytest.raises(SchemaError, match="said"):
            judge.all()
        with pytest.raises(SchemaError, match="said"):
            judge.again(boats)
        repeated, _ = judge.said()
        assert repeated.passed == ["ride.duration/boats", "ride.duration/swings", "ride.duration/swings"]
        assert repeated.findings == whole.findings
        judge.some([swings])
        assert judge.said()[0].passed is None

        def interrupted() -> Iterator[int]:
            yield boats
            raise RuntimeError("no more rides")

        judge.some([swings, wheel], record_passes=True)
        with pytest.raises(RuntimeError, match="no more rides"):
            judge.some(interrupted(), record_passes=True)
        previous, _ = judge.said()
        assert previous.passed == ["ride.duration/swings"]
        assert previous.findings == whole.findings

        def select_during_iteration() -> Iterator[int]:
            judge.some([swings], record_passes=True)
            yield wheel

        with pytest.raises(SchemaError, match="said"):
            judge.some(select_during_iteration())
        nested, _ = judge.said()
        assert nested.passed == ["ride.duration/swings"] and not nested.findings
        judge.some([boats])
        after, _ = judge.said()
        assert after.passed is None and not after.findings

        def stop(ride: object) -> None:
            raise RuntimeError("interrupted")

        judge.some([swings, wheel], record_passes=True)
        with monkeypatch.context() as patch:
            patch.setattr(judge.rule, "judge", stop)
            with pytest.raises(SchemaError, match="interrupted"):
                judge.some([swings], record_passes=True)
            with pytest.raises(SchemaError, match="interrupted"):
                judge.again(swings)
        judge.some([swings])
        clean, dependencies = judge.said()
        assert clean.passed is None and not clean.findings and dependencies == [swings]
        assert judge.all().passed is None
        assert judge.again(swings)[0].passed is None


def test_nested_park_selection_cannot_drain_the_running_judge() -> None:
    park = Use(Path("tests/park"))
    rows = {
        "crs": "OGC:CRS84",
        "post": [dict(id=name, geometry=[i * 1000, 0]) for i, name in enumerate("ABC")],
        "slide": [],
        "net": [],
    }
    rule = copy(park.rule("post.load"))
    with (
        closing(Map.of_rows(park.schema, rows)),
        closing(Judge(park.schema, rule)) as outer,
        closing(Judge(park.schema, park.rule("post.load"))) as inner,
    ):
        posts = core.subjects(outer.judges)

        def inspect(post: Post) -> Measured:
            if post.id == "B":
                inner.some(posts[:1], record_passes=True)
                assert inner.said()[0].passed == ["post.load/A"]
                with pytest.raises(ValueError, match="already running"):
                    outer.some(posts[:1], record_passes=True)
                with pytest.raises(SchemaError, match="already running"):
                    outer.said()
                with pytest.raises(SchemaError, match="already running"):
                    outer.all(record_passes=True)
            return Measured(0)

        rule.judge = inspect
        expected = ["post.load/A", "post.load/B", "post.load/C"]
        outer.some(posts, record_passes=True)
        assert outer.said()[0].passed == expected
        assert outer.all(record_passes=True).passed == expected
        assert outer.all().passed is None


@pytest.mark.parametrize("record_live", [False, True])
def test_live_edit_waits_for_the_selected_answers(record_live: bool) -> None:
    park = Use(Path("tests/park"))
    key = "post.pair/North@South"
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": "North", "geometry": [0, 0]}, {"id": "South", "geometry": [12000, 0]}],
    }
    move = {"crs": "OGC:CRS84", "post": [{"id": "North", "geometry": [11000, 0]}]}
    with closing(Map.of_rows(park.schema, rows)) as on:
        live = Live(on, [park.rule("post.pair")], record_passes=record_live)
        with closing(live.judges[0]) as judge:
            posts = core.subjects(judge.judges)
            judge.some(posts)
            assert judge.said()[0].passed is None
            judge.some(posts, record_passes=True)
            with pytest.raises(SchemaError, match="said"):
                live.change(move)
            assert judge.said()[0].passed == [key]
            assert judge.all(record_passes=True).passed == [key]

            live.change(move)
            after = live.outcome()
            assert after.passed == ([] if record_live else None)
            assert [f["key"] for f in after.findings] == [key]
            judge.some(posts)
            assert judge.said()[0].passed is None


def test_select_only_current_subjects_including_rejected_posts() -> None:
    park = Use(Path("tests/park"))
    rule = copy(park.rule("post.load"))
    rule.judge = lambda post: Measured(0)
    with closing(Map(park.schema)) as on, closing(Judge(park.schema, rule)) as judge:
        changed, _ = on.change(
            {
                "crs": "OGC:CRS84",
                "post": [{"id": "A", "geometry": [0, 0]}, {"id": "B"}, {"id": "C", "geometry": [10, 0]}],
                "corner": [{"id": "East"}],
            }
        )
        removed, _ = on.change({"crs": "OGC:CRS84", "removed": ["C"]})
        whole = judge.all(record_passes=True)
        assert whole.passed == ["post.load/A"] and len(whole.gaps) == 1
        a = next(n for n in changed if core.id_of(n) == "A")
        judge.some([*changed | removed, 12345, a], record_passes=True)
        selected, _ = judge.said()
        assert selected.passed == whole.passed * 2
        assert selected.gaps == whole.gaps and not selected.findings

        judge.some([a], record_passes=True)
        for bad in (-1, 2**31, 2**32 - 1, 2**32):
            with pytest.raises(OverflowError):
                judge.some([a, bad], record_passes=True)
        assert judge.said()[0].passed == whole.passed

        class SelectAgain:
            def __index__(self) -> int:
                judge.some([a], record_passes=True)
                return a

        with pytest.raises(SchemaError, match="said"):
            judge.some([SelectAgain()])  # type: ignore[list-item]
        assert judge.said()[0].passed == whole.passed
        with pytest.raises(SchemaError, match="said"):
            judge.again(SelectAgain())  # type: ignore[arg-type]
        selected, reads = judge.said()
        assert selected.passed == whole.passed and not reads
        assert judge.again(a)[1] == [a]


def test_select_many_rejected_posts_including_repeats() -> None:
    park = Use(Path("tests/park"))
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": f"P{i}"} for i in range(800)],
        "corner": [{"id": "East"}],
    }
    with closing(Map.of_rows(park.schema, rows)), closing(Judge(park.schema, park.rule("post.load"))) as judge:
        posts = core.subjects(judge.judges)
        assert len(posts) == 800
        selection = [*reversed(posts), posts[0]]
        judge.some([12345, *selection])
        answers, _ = judge.said()
        assert [gap["subjects"] for gap in answers.gaps] == sorted([core.id_of(n)] for n in selection)
        assert answers.passed is None and not answers.findings


def test_recheck_rejected_posts_after_an_edit() -> None:
    park = Use(Path("tests/park"))
    rows = {"crs": "OGC:CRS84", "post": [{"id": f"P{i}"} for i in range(1000)]}
    with closing(Map.of_rows(park.schema, rows)) as on, closing(Judge(park.schema, park.rule("post.load"))) as judge:
        posts = core.subjects(judge.judges)
        whole = judge.all()
        assert len(whole.gaps) == len(posts) == 1000
        assert [gap for n in posts for gap in judge.again(n)[0].gaps] == sorted(
            whole.gaps, key=lambda gap: int(gap["subjects"][0][1:])
        )
        on.change({"crs": "OGC:CRS84", "removed": ["P0"]})
        judge.some([posts[0], posts[1], 12345], record_passes=True)
        after, _ = judge.said()
        assert [gap["subjects"] for gap in after.gaps] == [["P1"]]
        assert after.passed == [] and not after.findings
