"""Old parks may already use the names of the new functions as columns."""

from pathlib import Path

from tests.test_schema import _loaded


def test_quantity_words_leave_polygon_columns_alone(tmp_path: Path) -> None:
    schema = """name = "park"
version = 1
crs = "OGC:CRS84"

[kind.Pit]
about = "A sand pit."
[kind.Pit.geometry]
holds = "polygon"
required = true
about = "Its border."
"""
    names = ("size", "area", "slope", "bearing", "m", "mm", "turn_to", "over")
    for name in names:
        schema += f'[kind.Pit.{name}]\nholds="number"\nabout="Survey."\n'
    loaded = _loaded(schema, tmp_path)
    assert {p.name for p in loaded.properties} >= set(names)
