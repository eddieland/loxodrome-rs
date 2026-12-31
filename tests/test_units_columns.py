"""Old parks may already use the names of the new functions as columns."""

from pathlib import Path

import pytest

from tests.test_schema import _loaded


@pytest.mark.parametrize("drawing", ["", "line", "polygon"])
def test_quantity_words_leave_columns_alone(tmp_path: Path, drawing: str) -> None:
    schema = """name = "park"
version = 1
crs = "OGC:CRS84"

[kind.Fence]
about = "A park fence."
"""
    if drawing:
        schema += f"""[kind.Fence.geometry]
holds = "{drawing}"
required = true
about = "Its course."
"""
    names = ("size", "area", "slope", "bearing", "m", "mm", "turn_to", "over")
    for name in names:
        schema += f'[kind.Fence.{name}]\nholds="number"\nabout="Survey."\n'
    loaded = _loaded(schema, tmp_path)
    assert {p.name for p in loaded.properties} >= set(names)


def test_old_size_rule_reads_the_column(tmp_path: Path) -> None:
    from tests.test_settings_decorator import command

    (tmp_path / "schema.toml").write_text("""name = "park"
version = 1
crs = "OGC:CRS84"
[kind.Pit]
about = "A sand pit."
[kind.Pit.geometry]
holds = "polygon"
required = true
about = "Its border."
[kind.Pit.size]
holds = "whole number"
about = "Surveyed size in square metres."
""")
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "size.toml").write_text('severity = "warning"\nmin_size_m2 = 5\nwhy = "Landing space"\n')
    (rules / "size.py").write_text('''from loxodrome.rules import AtLeast, Example, Measured, draw, fails, rule
from kinds import Pit


@rule("pit.size", version=1, limit=AtLeast("min_size_m2"))
def size(pit: Pit) -> Measured:
    """Use the survey even when the drawing covers less ground."""
    return Measured(pit.size)


BORDER: list[tuple[float, float]] = [(0, 0), (2, 0), (2, 2), (0, 2)]
EXAMPLES = [
    Example("Large", [draw(Pit, "P", BORDER, size=6)]),
    Example("Small", [draw(Pit, "P", BORDER, size=3)], fails("P", 3, at=(0, 0))),
]
''')
    command(tmp_path, "check", ".", "--text")
    command(tmp_path, "compile", "rules/size.py", "--out", "size.wasm")
