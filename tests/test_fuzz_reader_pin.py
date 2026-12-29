"""A book in the park library can fail an ISBN check without a map position."""

import ast
from typing import Any

import pytest
from loxodrome.rules import Point, SchemaError
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.example import Drawing
from loxodrome.rules.fuzz.maps import Layout

ORIGIN = {"lon_ndeg": 0, "lat_ndeg": 0}


def _book() -> dict[str, Any]:
    # ISBN prefix 978000000000 has weighted sum 38. Digit 2 passes and 3 fails.
    return {"key": "book.check/B2", "subjects": ["B2"], "measured": 1, "unit": "", "at": None}


def _pin(finding: dict[str, Any], *, located: bool) -> object:
    fields: list[dict[str, Any]] = [{"name": "digit", "type": "int", "link": [], "optional": False}]
    row: dict[str, Any] = {"id": "B2", "digit": 3}
    if located:
        fields.append({"name": "geometry", "type": "point", "link": [], "optional": False})
        row["geometry"] = [0, 0]
    kind = {"name": "book", "class": "Book", "is": [], "number": 0, "properties": fields}
    layout = Layout({"quantities": {}, "kinds": [kind]}, [{"rule": {}}])
    drawing = Drawing(layout, ".py", {"crs": "OGC:CRS84", "book": [row]})
    source = drawing.example("ISBN digit", {"findings": [finding]})
    [call] = [
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "fails"
    ]
    assert [ast.literal_eval(arg) for arg in call.args] == ["B2", 1]
    [pin] = [ast.literal_eval(kw.value) for kw in call.keywords if kw.arg == "at"]
    return pin


def test_reference_keeps_explicit_null_distinct_from_omitted_pin() -> None:
    missing = _book()
    del missing["at"]
    explicit, absent = compare.findings([_book(), missing], "")["findings"]
    assert "at" in explicit and explicit["at"] is None
    assert "at" not in absent


def test_explicit_null_cannot_be_replaced_by_a_subject_pin() -> None:
    for located in (False, True):
        with pytest.raises(SchemaError, match="book.check/B2: .*null pin"):
            _pin(_book(), located=located)


def test_omitted_pin_needs_a_real_vertex() -> None:
    book = _book()
    del book["at"]
    assert _pin(book, located=True) == (0, 0)
    with pytest.raises(SchemaError, match="book.check/B2: no pin or subject vertex"):
        _pin(book, located=False)


def test_real_origin_survives_reference_and_example() -> None:
    [located] = compare.findings([dict(_book(), at=ORIGIN)], "")["findings"]
    assert located["at"] == ORIGIN
    assert _pin(located, located=True) == (0, 0)


def test_required_point_still_rejects_missing_geometry() -> None:
    pytest.importorskip("numpy")
    from loxodrome.ext._positions import _shape

    with pytest.raises(SchemaError, match="missing geometry or coordinate"):
        _shape(None, Point, "shelf")


@pytest.mark.parametrize("shape", ["point", "line", "polygon"])
@pytest.mark.parametrize("pin", [{}, {"at": None}])
def test_null_park_geometry_cannot_supply_an_example_pin(shape: str, pin: dict[str, None]) -> None:
    field = {"name": "geometry", "type": shape, "link": [], "optional": True}
    kind = {"name": "gate", "class": "Gate", "is": [], "number": 0, "properties": [field]}
    layout = Layout({"quantities": {}, "kinds": [kind]}, [{"rule": {}}])
    rows = {"crs": "OGC:CRS84", "gate": [{"id": "G", "geometry": None}]}
    finding = {"key": "gate.lanes/G", "measured": 3, **pin}
    with pytest.raises(SchemaError, match="gate.lanes/G: .*pin"):
        Drawing(layout, ".py", rows).example("Park entrance", {"findings": [finding]})


@pytest.mark.parametrize(
    ("subject", "on"),
    [("A", "A@B"), ("A", "A@B#0"), ("C/D@E#F%2F", "C%2FD%40E%23F%252F/B@T#0:0:0")],
)
def test_omitted_pin_uses_first_judged_post(subject: str, on: str) -> None:
    field = {"name": "geometry", "type": "point", "link": [], "optional": False}
    kind = {"name": "post", "class": "Post", "is": [], "number": 0, "properties": [field]}
    layout = Layout({"quantities": {}, "kinds": [kind]}, [{"rule": {}}])
    rows = [{"id": "B", "geometry": [10000, 0]}, {"id": subject, "geometry": [0, 0]}]
    drawing = Drawing(layout, ".py", {"crs": "OGC:CRS84", "post": rows})
    finding = {"key": f"post.pair/{on}", "measured": 1}
    data = compare.findings([finding], "")
    source = drawing.example("Space between posts", data)
    assert f'fails("{on}", 1, at=(0.0, 0.0))' in source
    rows[1].pop("geometry")
    with pytest.raises(SchemaError, match="no pin or subject vertex"):
        drawing.example("Space between posts", data)
