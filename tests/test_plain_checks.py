"""The owner's wrong rules with their expected line, message and strict mypy result."""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import AtMost, Length, above, at_least, at_most, below, check, limit, mm, plain
from loxodrome.rules.rule import Above, AtLeast, Below

WRONG = sorted(Path("tests/plain/wrong").glob("*.txt"))


@pytest.mark.parametrize("file", WRONG, ids=lambda path: path.stem)
def test_refused(file: Path) -> None:
    source = file.read_text()
    tree = ast.parse(source)
    judge = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.decorator_list)
    [decorator] = judge.decorator_list
    assert isinstance(decorator, ast.Call)
    expected = re.search(r"^# (line \d+: .*)$", source, re.M)
    beside = re.search(r"^# beside it, a .toml file with: (.*)$", source, re.M)
    with pytest.raises(plain.Refused) as caught:
        plain.read(
            tree,
            judge,
            decorator,
            None if not beside else beside[1] != "nothing",
            plain.Literals(file, file.read_bytes().splitlines(True)),
        )
    assert expected and str(caught.value) == expected[1]


def test_mypy(tmp_path: Path) -> None:
    files = []
    for wrong in WRONG:
        source = wrong.read_text()
        if "# seen by mypy: yes" in source:
            file = tmp_path / f"wrong_{wrong.stem}.py"
            file.write_text(source)
            files.append(file)
    good = tmp_path / "good.py"
    good.write_text("""from loxodrome.rules import (
    AtMost, AtLeast, Above, Below, Length, Quantity, Result, check, limit, mm, rule,
    above, at_least, at_most, below, setting
)
from tests.park.kinds import Frame

class Mass(Quantity):
    units = {"g": 1}

@rule("frame.load", version=1, severity="error")
def load(frame: Frame,
         a_mm: AtMost[Length] = limit(mm(1), exact=True, why="a"),
         b_g: AtLeast[Mass] = limit(Mass(1, "g"), round_to=Mass(1, "g"), why="b"),
         c: Above[int] = limit(2, why="c"),
         d: Below[int] = limit(3, why="d"),
         n: int = setting(1, why="n")) -> Result:
    if n == 1:
        return check(mm(1) <= a_mm, Mass(1, "g") >= b_g, n > c, n < d)
    return check(at_most(mm(1), a_mm), at_least(Mass(1, "g"), b_g), above(n, c), below(n, d))
""")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--strict",
            "--explicit-package-bases",
            "--no-error-summary",
            str(good),
            *map(str, files),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1, result.stderr
    assert {Path(line.partition(":")[0]).name for line in result.stdout.splitlines() if ": error:" in line} == {
        f.name for f in files
    }, result.stdout


def test_comparisons_are_not_booleans() -> None:
    high: AtMost[Length] = limit(mm(1), exact=True, why="height")
    assert check(mm(3) <= high).value == mm(3)
    assert mm(3) <= mm(4)
    for comparison in (
        mm(3) <= high,
        at_most(mm(3), high),
        below(3, Below("upper")),
        above(3, Above("lower")),
        at_least(3, AtLeast("floor")),
    ):
        with pytest.raises(TypeError, match="no yes or no"):
            bool(comparison)
