"""Follow each repair on the same map, keeping unknown values unknown."""

import json
import subprocess
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map

LOX = Path(".venv/bin/lox").resolve()
PARK = Path("tests/park")
RULE = "rules/chute_steep.py"
CRS = "OGC:CRS84"


def park_map(tmp_path: Path, rule: str) -> Path:
    (tmp_path / "rules").mkdir()
    for path in ("schema.toml", rule, rule.removesuffix(".py") + ".toml"):
        (tmp_path / path).write_text((PARK / path).read_text().replace("from tests.park.", "from "))
    return tmp_path / "garden.json"


@pytest.fixture
def garden(tmp_path: Path) -> Path:
    return park_map(tmp_path, RULE)


def run(file: Path, *args: str, status: int = 0) -> str:
    done = subprocess.run([LOX, *args, "--map", file], cwd=file.parent, capture_output=True, text=True)
    assert done.returncode == status, done
    if status and "--json" not in args:
        assert file.name in done.stderr + done.stdout
    assert "panicked" not in done.stderr and "Traceback" not in done.stderr
    if status == 3:
        assert json.loads(done.stdout)["problems"][0]["fatal"]
    return done.stdout if "--json" in args else done.stderr + done.stdout


def repaired(file: Path, rows: dict[str, Any]) -> dict[str, Any]:
    file.write_text(json.dumps(rows))
    report = json.loads(run(file, "judge", "--json"))
    assert not report["findings"] and not report["stopped"] and not report["problems"]
    assert "wrong" not in json.loads(run(file, "try", RULE, "--json"))
    return dict(report)


def test_first_bad_number_is_the_first_row_to_fix(garden: Path) -> None:
    first = dict(id="A", geometry=[[0, 0], [10000, 0]], tested_with=250)
    rows = dict(crs=CRS, units={"net": {"tested_with": "kg"}}, net=[first, dict(first, id="B")])
    schema = Use(PARK).schema
    good = json.dumps(rows)
    bad = good.replace("250", "1e999", 1).replace("250", "NaN")
    for row, raw in [(1, bad), (2, bad.replace("1e999", "250"))]:
        garden.write_text(raw)
        hint = f"net row {row}"
        with pytest.raises(SchemaError, match=hint):
            Map.of_rows(schema, raw)
        for cmd, status in [(["judge"], 3), (["try", RULE], 1)]:
            message = run(garden, *cmd, status=status)
            assert hint in message and "finite" in message
    with closing(Map.of_rows(schema, good)) as on:
        assert not on.findings
    repaired(garden, rows)


def test_nan_in_a_height_keeps_its_place(garden: Path) -> None:
    chute = dict(id="C", geometry=[[0, 0, None], [10000, 0, 0]])
    rows = dict(crs=CRS, chute=[chute])
    garden.write_text(json.dumps(rows).replace("null", "NaN"))
    for cmd, status in [(["judge"], 3), (["try", RULE], 1)]:
        message = run(garden, *cmd, status=status)
        assert "chute row 1" in message and "null" in message and "height" in message
    assert [g["reason"] for g in repaired(garden, rows)["gaps"]] == ["missing_height"]


def test_remove_the_unit_from_a_boolean(garden: Path) -> None:
    rows = dict(crs=CRS, chute=[dict(id="C", geometry=[[0, 0, 0], [10000, 0, 0]], is_wet=True)])
    garden.write_text(json.dumps(dict(rows, units={"chute": {"is_wet": "m"}})))
    for cmd, status in [(["judge"], 4), (["try", RULE], 0)]:
        message = run(garden, *cmd, status=status)
        assert "chute row 1" in message and "Remove" in message and "units.chute.is_wet" in message
    assert not repaired(garden, rows)["gaps"]


def test_use_a_printable_ascii_id(garden: Path) -> None:
    post = dict(id="é", geometry=[0, 0])
    garden.write_text(json.dumps(dict(crs=CRS, post=[post])))
    for cmd, status in [(["judge"], 4), (["try", RULE], 0)]:
        message = run(garden, *cmd, status=status)
        assert "post row 1" in message and "1 to 64 printable ASCII" in message and "without spaces" in message
    repaired(garden, dict(crs=CRS, post=[dict(post, id="e" * 64)]))


def test_try_distinguishes_an_omitted_map_from_an_empty_object(garden: Path) -> None:
    cmd = [str(LOX), "try", RULE]
    assert "--map FILE" in subprocess.check_output(cmd, cwd=garden.parent, text=True)
    garden.write_text("{}")
    message = run(garden, "try", RULE, status=1)
    assert "crs" in message and CRS in message and "--map FILE" not in message
    repaired(garden, {"crs": CRS})
