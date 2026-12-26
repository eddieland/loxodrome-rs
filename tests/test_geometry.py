"""Geometry properties in the invented park. Python reference for tests/geometry.mjs."""

import json
import math
import struct
import sys
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from loxodrome.ext.tables import open_map
from loxodrome.rules import core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map

from example.judge import judge

PARK = Path("tests/garden")
DOCS = Path("docs/geometry")
CRS = "OGC:CRS84"


@contextmanager
def _map(file: Path = PARK / "schema.toml") -> Iterator[None]:
    handle = core.open_map(core.print_schema("layout", str(file)))
    try:
        yield
    finally:
        core.drop_map(handle)


def _read(**tables: Any) -> list[dict[str, Any]]:
    core.edit(json.dumps({"crs": CRS, **tables}))
    return json.loads(core.validation(""))  # type: ignore[no-any-return]


def test_coordinates_and_types(tmp_path: Path) -> None:
    import pytest

    with _map():
        _read(chute=[{"id": "C", "geometry": [[0, 0, 50], [50, 0, 0]]}])
        for bad in ("{}", '{"crs":"park-floor"}'):
            with pytest.raises(ValueError, match="schema requires OGC:CRS84"):
                core.edit(bad)
        assert len(core.things(3)) == 1
        (failure,) = _read(chute=[{"id": "C", "geometry": [[0, 120000000000, 0], [0, 120000000010, 0]]}])
        assert "swapped" in failure["detail"]
        assert not core.things(3)
    file = tmp_path / "schema.toml"
    good = (PARK / "schema.toml").read_text()
    for old, new, message in [
        ('crs = "OGC:CRS84"', "", "crs"),
        ('datum = "park-bench-1"', "", "datum"),
        ("primary = true", "", "exactly one"),
        ('holds = "point_z"', 'holds = "point_z"\nprimary = true', "exactly one"),
        ('holds = "multi_line"', 'holds = "multi_line"\nunit = "mm"', "no heights"),
        ('holds = "whole number"', 'holds = "whole number"\nmay_be_none = true', "cannot be both"),
    ]:
        file.write_text(good.replace(old, new))
        with pytest.raises(ValueError, match=message):
            core.print_schema("layout", str(file))
    for name in ("at", "heights_mm", "length"):
        file.write_text(good.replace("Bed.soil", f"Bed.{name}"))
        assert json.loads(core.print_schema("layout", str(file)))["kinds"][0]["properties"][0]["name"] == name


def test_bad_data_is_local_and_repairable() -> None:
    import pytest

    with _map():
        for z in [None, "0", 1.5, 2147483648]:
            errors = _read(chute=[{}, {"id": "slide", "geometry": [[0, 0, 0], [30, 0, z]]}])
            assert [e["rule"] for e in errors] == ["schema.height", "schema.id"]
            assert errors[1]["subjects"] == [] and errors[1]["at"] is None
            assert len(core.things(3)) == 1
            assert errors[0]["measured"] == 1 and errors[0]["at"]["lon_ndeg"] == 30
        with pytest.raises(ValueError, match="why"):
            core.validation('["schema.height"]\nseverity="warning"')
        assert not _read(chute=[{"id": "slide", "geometry": [[0, 0, 0], [30, 0, -2147483648]]}])
        (thing,) = core.things(3)
        assert core.place_height(core.place_on(thing, 1)) == -2147483648000
        door = json.loads((PARK / "park.json").read_text())["door"][1]
        (missing,) = _read(door=[door])
        assert "absent" in missing["detail"]
        (bad,) = _read(door=[dict(door, sill_um="0")])
        assert "invalid" in bad["detail"] and bad["at"]["lon_ndeg"] == 70000
        assert not _read(door=[dict(door, sill_um=0)])


def test_mixed_survey() -> None:
    with _map(DOCS / "mixed.toml"):
        core.edit((DOCS / "mixed.json").read_text())
        (error,) = json.loads(core.validation(""))
        assert error["key"] == "schema.height/otter@geometry"
        assert error["measured"] == 2
        (walk,) = core.things(1)
        assert math.isnan(core.place_height(core.place_on(walk, 1)))
        assert core.place_height(core.place_on(walk, 0)) == 370000
        errors = _read(creek_walk=[{"id": "reed", "geometry": [[0, 0, None], [40, 0, 1.5]]}])
        assert len(errors) == 2 and any(e["subjects"] == ["reed"] for e in errors)


def test_hole_and_rims() -> None:
    with _map():
        bed = json.loads((PARK / "park.json").read_text())["bed"][0]
        assert not _read(bed=[bed])
        drawing = int(core.number_of(core.things(0)[0], 0))
        for i, answer in ((0, 1), (4, 1)):
            assert core.area_holds(drawing, core.place_on(drawing, i)) == answer
        for x, answer in ((5000, 1), (18000, 0), (45000, 0)):
            assert core.area_holds(drawing, core.place_at(0.000018, x / 1e9, 0, 0, 0)) == answer
        for corners in ([[0, 0], [2, 2], [0, 2], [2, 0]], [[0, 0], [0, 2], [2, 2], [0, 0]], [[1, 1], [1, 2], [2, 2]]):
            (error,) = _read(bed=[{"id": "lily", "soil": dict(bed["soil"], shell=corners)}])
            assert error["rule"] == "schema.geometry"
            assert not core.things(0)


def test_rings_and_parts_from_columns() -> None:
    import pytest

    pa = pytest.importorskip("pyarrow")
    schema = Use(PARK).schema
    data = json.loads((PARK / "park.json").read_text())
    soil = data["bed"][0]["soil"]
    parts = [soil["shell"], *soil["holes"]]
    lines = data["walk"][0]["geometry"]

    def table(name: str, vertices: list[Any], binary: bool) -> Any:
        polygon = name == "soil"
        kind = "polygon" if polygon else "multilinestring"
        pairs = [[(x / 1e9, y / 1e9) for x, y in part] for part in vertices]
        if binary:
            raw = struct.pack("<BII", 1, 3 if polygon else 5, len(pairs))
            for part in pairs:
                order = "<" if polygon else ">"
                if not polygon:
                    raw += struct.pack(">BI", 0, 2)
                raw += struct.pack(order + "I", len(part))
                raw += b"".join(struct.pack(order + "dd", *pair) for pair in part)
            array = pa.array([raw])
            kind = "wkb"
        else:
            xy = pa.struct([("x", pa.float64()), ("y", pa.float64())])
            array = pa.array([pairs], type=pa.list_(pa.list_(xy)))
        field = pa.field(
            name,
            array.type,
            metadata={"ARROW:extension:name": "geoarrow." + kind, "ARROW:extension:metadata": json.dumps({"crs": CRS})},
        )
        return pa.table({"id": [name]}).append_column(field, array)

    def measures() -> tuple[float, float]:
        assert not json.loads(core.validation(""))
        return core.area_size(int(core.number_of(core.things(0)[0], 0))), core.line_length(
            int(core.number_of(core.things(1)[0], 1))
        )

    with closing(Map.of_rows(schema, {"crs": CRS, "bed": data["bed"], "walk": data["walk"][:1]})):
        expected = measures()
    for binary in (False, True):
        with closing(
            open_map(
                schema, bed=table("soil", [p + [p[0]] for p in parts], binary), walk=table("geometry", lines, binary)
            )
        ):
            assert measures() == expected
        with closing(open_map(schema, bed=table("soil", parts, binary))):
            assert "unclosed ring" in core.validation("")


if __name__ == "__main__":
    profile = Path(sys.argv[1]).read_text() if sys.argv[1] else ""
    print(json.dumps(judge(Use(PARK), json.loads((PARK / "park.json").read_text()), profile)))


def test_refuse_a_word_with_no_answer(tmp_path: Path, capfd: Any, monkeypatch: Any) -> None:
    use = Use(PARK)
    say = tmp_path / "rule.json"
    source = tmp_path / "rule.py"
    target = tmp_path / "module.wasm"
    kinds = tmp_path / "kinds.py"
    for word, before, after, message in [
        ("chute.drop", "GeoLineZ", "GeoLine", "height_um"),
        ("walk.length", "walk.geometry.length()", "walk.geometry.start()", "start"),
        ("chute.drop", "needs", "[]", "reads a height"),
    ]:
        rule = use.rule(word)
        section = json.loads(rule.said(use.schema))
        if before == "needs":
            section["rule"]["needs"] = []
        say.write_text(json.dumps(section))
        kinds.write_text((PARK / "kinds.py").read_text().replace(before, after))
        source.write_text(rule.file.read_text().replace(before, after).replace("tests.garden.kinds", "kinds"))
        with monkeypatch.context() as patch:
            patch.chdir(tmp_path)
            assert core.command("compile", ["rule.py", str(say), str(target)]) == 2
        assert message in capfd.readouterr().err
