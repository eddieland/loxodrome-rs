"""Only selected tracks on the park audio tour should contribute passing comparisons."""

from collections.abc import Iterator
from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules import Measured, SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map

from tests.park.kinds import Post


def test_selected_track_durations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "soundcheck"
    rules = folder / "rules"
    rules.mkdir(parents=True)
    (folder / "schema.toml").write_text("""
name = "soundcheck"
version = 1
crs = "OGC:CRS84"
[kind.Track]
about = "One stop on the park audio tour."
[kind.Track.geometry]
holds = "point"
required = true
about = "Where the recording was made."
[kind.Track.duration_s]
holds = "whole number"
about = "Duration in seconds."
""")
    (rules / "duration.py").write_text('''
from soundcheck.kinds import Track
from loxodrome.rules import AtMost, Measured, rule

@rule("track.duration", version=1, limit=AtMost("max_duration_s"))
def duration(track: Track) -> Measured:
    """Check that the track fits its slot."""
    return Measured(track.duration_s).at(track.place())
''')
    (rules / "duration.toml").write_text('severity="error"\nmax_duration_s=60\nwhy="One minute per slot"')
    use = Use(folder)
    rows = {
        "crs": "OGC:CRS84",
        "track": [
            dict(id="intro", duration_s=15, geometry=[0, 0]),
            dict(id="theme", duration_s=60, geometry=[10000, 0]),
            dict(id="mix", duration_s=61, geometry=[20000, 0]),
        ],
    }
    with closing(Map.of_rows(use.schema, rows)), closing(Judge(use.schema, use.rule("track.duration"))) as judge:
        tracks = {core.id_of(n): n for n in core.subjects(judge.judges)}
        intro, theme, mix = tracks["intro"], tracks["theme"], tracks["mix"]
        whole = judge.all(record_passes=True)
        assert whole.passed == ["track.duration/intro", "track.duration/theme"]
        assert [f["key"] for f in whole.findings] == ["track.duration/mix"]

        with pytest.raises(OverflowError):
            judge.some([-1], record_passes=True)
        judge.some([mix])
        with pytest.raises(OverflowError):
            judge.some([-1])
        with pytest.raises(SchemaError, match="said"):
            judge.all()
        with pytest.raises(SchemaError, match="said"):
            judge.again(theme)
        with pytest.raises(SchemaError, match="said"):
            judge.lay()
        judge.some([mix])
        pending, dependencies = judge.said()
        assert pending.findings == whole.findings * 2
        assert pending.passed is None and dependencies == []
        assert judge.all().findings == whole.findings

        judge.some(iter([theme]), record_passes=True)
        selected, dependencies = judge.said()
        assert dependencies == []
        assert selected.passed == ["track.duration/theme"]
        assert not selected.findings and not selected.gaps and not selected.pass_readings

        core.judge_reads(judge.number, 1)
        try:
            ordinary, reads = judge.again(theme)
            assert ordinary.passed is None and not ordinary.findings and reads == [theme]
            judge.some([intro], record_passes=True)
            assert judge.said()[1] == [intro]
            judge.some([mix])
            assert judge.said()[1] == [mix]
        finally:
            core.judge_reads(judge.number, 0)

        judge.some([])
        with pytest.raises(SchemaError, match="said"):
            judge.all()
        assert judge.said()[0].passed is None
        judge.some([], record_passes=True)
        assert judge.said()[0].passed == []
        judge.some([theme, mix], record_passes=True)
        with pytest.raises(OverflowError):
            judge.some([-1], record_passes=True)
        judge.some([intro, theme], record_passes=True)
        with pytest.raises(SchemaError, match="said"):
            judge.some([intro])
        with pytest.raises(SchemaError, match="said"):
            judge.all()
        with pytest.raises(SchemaError, match="said"):
            judge.again(intro)
        repeated, _ = judge.said()
        assert repeated.passed == ["track.duration/intro", "track.duration/theme", "track.duration/theme"]
        assert repeated.findings == whole.findings
        judge.some([theme])
        assert judge.said()[0].passed is None

        def interrupted() -> Iterator[int]:
            yield intro
            raise RuntimeError("no more tracks")

        judge.some([theme, mix], record_passes=True)
        with pytest.raises(RuntimeError, match="no more tracks"):
            judge.some(interrupted(), record_passes=True)
        previous, _ = judge.said()
        assert previous.passed == ["track.duration/theme"]
        assert previous.findings == whole.findings

        def select_during_iteration() -> Iterator[int]:
            judge.some([theme], record_passes=True)
            yield mix

        with pytest.raises(SchemaError, match="said"):
            judge.some(select_during_iteration())
        nested, _ = judge.said()
        assert nested.passed == ["track.duration/theme"] and not nested.findings
        judge.some([intro])
        after, _ = judge.said()
        assert after.passed is None and not after.findings

        def stop(track: object) -> None:
            raise RuntimeError("interrupted")

        judge.some([theme, mix], record_passes=True)
        with monkeypatch.context() as patch:
            patch.setattr(judge.rule, "judge", stop)
            with pytest.raises(SchemaError, match="interrupted"):
                judge.some([theme], record_passes=True)
            with pytest.raises(SchemaError, match="interrupted"):
                judge.again(theme)
        judge.some([theme])
        clean, dependencies = judge.said()
        assert clean.passed is None and not clean.findings and dependencies == [theme]
        assert judge.all().passed is None
        assert judge.again(theme)[0].passed is None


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
