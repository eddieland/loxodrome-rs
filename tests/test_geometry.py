"""The park's survey through the same guarded imports compiled rules use."""

import math
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map

park = Use(Path("tests/survey"))
crs = "OGC:CRS84"


def survey(first: Any = 0, last: Any = -37) -> dict[str, Any]:
    return {"crs": crs, "chute": [{"id": "elm", "descent": [[120000000000, 2, first], [120000004000, 2, last]]}]}


def test_anonymous_repair_matches_every_height_of_the_named_descent() -> None:
    rows = survey()
    rows["chute"][0]["id"] = ""
    with closing(Map.of_rows(park.schema, rows)) as on:
        [anonymous] = on.findings
        assert anonymous["rule"] == "schema.invalid_id"
        other = survey(last=-38)
        other["chute"][0]["id"] = "ash"
        on.change(other)
        assert on.findings == [anonymous]
        on.change(survey())
        assert not on.findings


def test_height_has_its_own_promise() -> None:
    with closing(Map.of_rows(park.schema, survey(None))) as on:
        [bad] = on.findings
        assert bad["rule"] == "schema.height" and bad["row"] == 1
        assert bad["severity"] == "warning"
        core.begin(0, -1)
        line = core.geometry_of(0, 0, 1)
        assert core.geometry_length(line) > 0
        end = core.geometry_vertex(line, -1)
        assert core.place_lon_ndeg(end) == 120000004000
        with pytest.raises(ValueError, match="blocked"):
            core.vertex_height(end, 1)
        assert core.read_status() == 1
        on.change(survey(-2147483648, 2147483647))
        assert on.findings == []
        core.begin(0, -1)
        line = core.geometry_of(0, 0, 1)
        assert core.vertex_height(core.geometry_vertex(line, 0), 1) == -2147483648000
        assert core.vertex_height(core.geometry_vertex(line, -1), 1) == 2147483647000


@pytest.mark.parametrize("height", [False, 1.5, "8", -2147483649, 2147483648])
def test_malformed_samples_remain_one_finding(height: Any) -> None:
    with closing(Map.of_rows(park.schema, survey(height, None))) as on:
        [bad] = on.findings
        assert bad["rule"] == "schema.height" and bad["measured"] == 0


def test_no_handles_survive_a_call_map_switch_or_edit() -> None:
    with closing(Map.of_rows(park.schema, survey())) as on:
        for invalidate in (lambda: core.begin(0, -1), on.use, lambda: on.change(survey(58))):
            core.begin(0, -1)
            old = core.geometry_of(0, 0, 1)
            vertex = core.geometry_vertex(old, 0)
            invalidate()
            new = core.geometry_of(0, 0, 1)
            assert old != new
            assert core.geometry_vertex(new, 0) != vertex
            with pytest.raises(ValueError, match="expired"):
                core.geometry_length(old)
            core.begin(0, -1)
            with pytest.raises(ValueError, match="expired"):
                core.vertex_height(vertex, 1)
        for attempt in (
            lambda: core.geometry_length(0),
            lambda: core.geometry_length(-2147483648),
            lambda: core.geometry_of(0, 1, 1),
            lambda: core.geometry_of(0, 0, 2),
            lambda: core.geometry_size(core.geometry_of(0, 0, 1)),
            lambda: core.vertex_height(core.place_on(0, 0), 1),
            lambda: core.vertex_height(core.geometry_vertex(core.geometry_of(0, 0, 1), 0), 2),
        ):
            core.begin(0, -1)
            with pytest.raises(ValueError, match="invalid"):
                attempt()
            assert core.read_status() == 2


def test_optional_sample_and_required_sample_differ() -> None:
    full = Use(Path("tests/park")).schema
    plan = [[0, 0, None], [20000, 0, 0]]
    with closing(Map.of_rows(full, {"crs": crs, "chute": [{"id": "elm", "geometry": plan}]})) as on:
        assert on.findings == []
        core.begin(0, -1)
        line = core.geometry_of(0, full.module.Chute.geometry.number, 2)
        assert math.isnan(core.vertex_height(core.geometry_vertex(line, 0), 2))
        assert core.vertex_height(core.geometry_vertex(line, -1), 2) == 0


def test_an_edit_must_name_the_frame_and_is_atomic() -> None:
    with closing(Map.of_rows(park.schema, survey())) as on:
        for data in ({}, {"crs": "EPSG:4326"}, {"crs": {"flat": "park"}}):
            with pytest.raises(SchemaError, match="OGC:CRS84|not built yet") as error:
                on.change({**data, "removed": ["elm"]})
            assert len(str(error.value).splitlines()) == 1
            assert core.id_of(0) == "elm"


def test_an_interpolated_place_belongs_to_its_survey() -> None:
    rows = survey(4)
    rows["chute"].append({**rows["chute"][0], "id": "ash"})
    with closing(Map.of_rows(park.schema, rows)):
        core.begin(0, -1)
        elm = core.geometry_of(0, 0, 1)
        ash = core.geometry_of(1, 0, 1)
        with pytest.raises(ValueError, match="invalid"):
            core.geometry_height(elm, core.geometry_vertex(ash, 0))


def test_catching_a_block_does_not_rescue_a_pass() -> None:
    from copy import copy

    from loxodrome.rules import Measured
    from loxodrome.rules.run import Judge

    def caught(chute: Any) -> Measured:
        try:
            chute.descent.end().height_um()
        except ValueError:
            # A drawing helper can empty the shelves, and asking for the
            # map's findings reselects the same map. Neither ends the call.
            core.begin(-1, -1)
            assert on.findings
            return Measured(0)
        return Measured(1600000)

    rule = copy(park.rule("chute.drop"))
    rule.judge = caught
    with closing(Map.of_rows(park.schema, survey(None))) as on, closing(Judge(park.schema, rule)) as judge:
        outcome = judge.all()
        assert not outcome.findings
        [gap] = outcome.gaps
        assert gap["cause"] == on.findings[0]["key"]
        on.change(survey())
        assert judge.all().findings[0]["measured"] == 1600000


@pytest.mark.parametrize("inside_first", [False, True])
@pytest.mark.parametrize("catch", [False, True])
@pytest.mark.parametrize("sound", [0, 1, 2])
def test_nested_judgements_keep_their_own_failed_read(inside_first: bool, catch: bool, sound: int) -> None:
    from copy import copy

    from loxodrome.rules import Measured
    from loxodrome.rules.run import Judge, Outcome

    # The two broken surveys must point to different findings. The sound
    # survey must still produce its own verdict, wherever it is in the stack.
    ids = ["elm", "oak", "ash"]
    rows = [
        {"id": name, "descent": [[0, 0, 1600 if i == sound else None], [10000, 0, 0]]} for i, name in enumerate(ids)
    ]
    answers: dict[int, tuple[Outcome, list[int]]] = {}

    def run(i: int) -> None:
        def inside() -> None:
            if i + 1 < len(ids):
                run(i + 1)

        def read(chute: Any) -> Measured:
            if inside_first:
                inside()
            try:
                return Measured(chute.descent.start().height_um())
            except ValueError:
                if not catch:
                    raise
                return Measured(0)
            finally:
                if not inside_first:
                    inside()

        rule = copy(park.rule("chute.drop"))
        rule.judge = read
        with closing(Judge(park.schema, rule)) as judge:
            answers[i] = judge.again(i)

    with closing(Map.of_rows(park.schema, {"crs": crs, "chute": rows})) as on:
        causes = {f["subjects"][0]: f["key"] for f in on.findings}
        run(0)
        for i, name in enumerate(ids):
            outcome, reads = answers[i]
            if i == sound:
                assert not outcome.gaps
                assert [f["key"] for f in outcome.findings] == [f"chute.drop/{name}"]
            else:
                assert not outcome.findings
                [gap] = outcome.gaps
                assert (gap["key"], gap["cause"]) == (f"chute.drop/{name}", causes[name])
            assert reads == [i]
        # No earlier failure leaks into a subsequent judgement.
        with closing(Judge(park.schema, park.rule("chute.drop"))) as later:
            assert [f["key"] for f in later.again(sound)[0].findings] == [f"chute.drop/{ids[sound]}"]


def test_inner_survey_failure_does_not_change_an_outer_missing_value() -> None:
    from copy import copy

    from loxodrome.rules import Measured
    from loxodrome.rules.run import Judge

    use = Use(Path("tests/park"), only=Path("tests/park/rules/chute_grade.py"))
    grade = use.rule("chute.grade")
    plan = [[0, 0, 1600], [10000, 0, 0]]
    rows = [
        {"id": "west", "geometry": plan},
        {"id": "east", "geometry": [[0, 0, "bad"], [10000, 0, 0]], "is_wet": False},
    ]

    def read(chute: Any) -> Measured:
        with closing(Judge(use.schema, grade)) as inside:
            [gap] = inside.again(1)[0].gaps
            assert gap["cause"] == "schema.height/east@geometry"
        return Measured(int(chute.is_wet))

    rule = copy(grade)
    rule.judge = read
    with closing(Map.of_rows(use.schema, {"crs": crs, "chute": rows})), closing(Judge(use.schema, rule)) as outer:
        [missing] = outer.again(0)[0].gaps
        assert missing["key"] == "chute.grade/west"
        assert (missing["reason"], missing["about"]) == ("missing_value", "is_wet")
        assert "cause" not in missing


@pytest.mark.parametrize("with_shown_place", [False, True])
@pytest.mark.parametrize("located", [False, True])
def test_nested_survey_failure_keeps_the_pins_of_outer_emissions(with_shown_place: bool, located: bool) -> None:
    from copy import copy

    from loxodrome.rules import Measured, emit
    from loxodrome.rules.run import Judge

    base = park.rule("chute.drop")
    rows = survey(1600)
    rows["chute"].append({**survey(None)["chute"][0], "id": "ash"})

    def emit_and_check(chute: Any) -> Measured:
        descent = chute.descent
        end = descent.end()
        measurement = Measured(descent.start().height_um()).at(end)
        if with_shown_place:
            measurement.show(top=descent.start())
        if located:
            start = descent.start()
            emit(chute, lambda: Measured(1600000).at(start), start)
            emit(chute, lambda: measurement, end)
        else:
            emit(chute, measurement)
        with closing(Judge(park.schema, base)) as nested:
            [gap] = nested.again(1)[0].gaps
            assert gap["cause"] == "schema.height/ash@descent"
        assert math.isnan(core.place_lon_ndeg(end._n))
        return Measured.nothing()

    rule = copy(base)
    rule.judge = emit_and_check
    with closing(Map.of_rows(park.schema, rows)), closing(Judge(park.schema, rule)) as outer:
        answer, _ = outer.again(0)
        assert not answer.gaps
        key = "chute.drop/elm@elm"
        if located:
            first, finding = answer.findings
            assert first["key"] == key + "#0"
            assert first["at"] == {"lon_ndeg": 120000000000, "lat_ndeg": 2}
            assert finding["key"] == key + "#1"
        else:
            [finding] = answer.findings
            assert finding["key"] == key
        assert finding["measured"] == 1600000
        assert finding["at"] == {"lon_ndeg": 120000004000, "lat_ndeg": 2}
        assert finding["shown"] == ({"top": {"lon_ndeg": 120000000000, "lat_ndeg": 2}} if with_shown_place else {})


@pytest.mark.parametrize("change", ["edit", "switch"])
def test_a_rule_cannot_return_a_reading_after_a_map_change(change: str) -> None:
    from copy import copy

    from loxodrome.rules import Measured
    from loxodrome.rules.run import Judge

    with closing(Map.of_rows(park.schema, survey(1600))) as on, closing(Map.of_rows(park.schema, survey())) as other:
        on.use()

        def change_while_reading(chute: Any) -> Measured:
            height = chute.descent.start().height_um()
            if change == "edit":
                on.change(survey(0))
            else:
                other.use()
                height = chute.descent.start().height_um()
                on.use()
            return Measured(height)

        rule = copy(park.rule("chute.drop"))
        rule.judge = change_while_reading
        with closing(Judge(park.schema, rule)) as judge:
            with pytest.raises(SchemaError, match="changed while the rule was running"):
                judge.all()


def test_an_explicit_gap_cannot_hide_a_vertex_from_an_earlier_call() -> None:
    from copy import copy

    from loxodrome.rules import Measured, NoVerdict
    from loxodrome.rules.run import Judge

    with closing(Map.of_rows(park.schema, survey())):
        core.begin(0, -1)
        previous = park.schema.module.Chute(0).descent.start()

        def caught(chute: Any) -> Measured:
            try:
                previous.height_um()
            except ValueError:
                raise NoVerdict("cannot_measure", chute) from None
            return Measured(0)

        rule = copy(park.rule("chute.drop"))
        rule.judge = caught
        with closing(Judge(park.schema, rule)) as judge:
            with pytest.raises(SchemaError, match="invalid or expired geometry view"):
                judge.all()


def test_building_a_plan_only_checks_the_survey_when_height_is_read() -> None:
    with closing(Map.of_rows(park.schema, survey(None))):
        core.begin(0, -1)
        line = core.geometry_of(0, 0, 1)
        made = core.line_new()
        assert core.line_add(made, core.geometry_vertex(line, 0)) == 1
        assert core.line_add(made, core.geometry_vertex(line, -1)) == 2
        assert core.line_length(made) > 0
        assert core.read_status() == 0
        side = core.list_new()
        core.list_add(side, made)
        with pytest.raises(ValueError, match="blocked"):
            core.along_open(2, side, -1)
        assert core.read_status() == 1


def test_a_missing_number_withholds_only_that_number(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules.describe import typescript
    from loxodrome.rules.load import schema_at

    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "park_gate"
    folder.mkdir()
    (folder / "schema.toml").write_text(
        """name = "park"
version = 2
crs = "OGC:CRS84"
[kind.Gate]
about = "The gate to the playground."
[kind.Gate.sill_um]
holds = "whole number"
about = "The height of the threshold."
required = true
severity = "info"
[kind.Gate.route]
holds = "line"
required = false
about = "The way to the sand."
"""
    )
    schema = schema_at(folder)
    types = typescript(schema)
    assert "sill_um: number;" in types and "route?: Position[]" in types
    gate = schema.module.Gate
    assert hasattr(gate, "length")
    with closing(Map.of_rows(schema, {"crs": crs, "gate": [{"id": "west", "route": [[0, 0], [5, 6]]}]})) as on:
        [missing] = on.findings
        assert missing["key"] == "schema.required/west@sill_um"
        assert missing["severity"] == "info" and missing["row"] == 1
        core.begin(0, -1)
        assert gate(0).length() == gate(0).route.length()
        assert gate(0).length().count("um") > 0
        with pytest.raises(ValueError, match="blocked"):
            _ = gate(0).sill_um
        on.change({"crs": crs, "gate": [{"id": "west", "sill_um": 0}]})
        assert not on.findings
        core.begin(0, -1)
        assert gate(0).sill_um == 0
        assert not gate(0).knows(gate.route)
        with pytest.raises(ValueError, match="blocked"):
            _ = gate(0).route
        on.change({"crs": crs, "gate": [{"id": "west", "sill_um": 0, "route": None}]})
        core.begin(0, -1)
        assert gate(0).knows(gate.route)
        assert gate(0).route is None
