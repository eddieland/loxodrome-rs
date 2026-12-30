"""Check the original source and its format 3 module against the same examples."""

import json
import re
from pathlib import Path
from types import ModuleType

import pytest
from loxodrome.rules import SchemaError, core, settings
from loxodrome.rules.check import check
from loxodrome.rules.load import Loaded, Use

from tests.test_plain_checks import WRONG

SCHEMA = Use(Path("tests/park")).schema
SOURCE = '''
from loxodrome.rules import (
    AtMost, Above, Example, Length, Result, check, draw, fails, height_at, limit, mm, rule,
    above, at_most, setting, Skip, no_verdict,
)
from tests.park.kinds import Chute

@rule("chute.dual", version=1, severity="error")
def dual(
    chute: Chute,
    top_mm: AtMost[Length] = limit(mm(2000), round_to=mm(1), range=(mm(1500), mm(2500)), why="platform"),
    bottom_mm: Above[Length] = limit(mm(0), exact=True, range=(mm(-1), mm(150)), why="off the ground"),
    run_mm: Length = setting(mm(500), range=(mm(300), mm(700)), why="skip steps"),
) -> Result:
    """Check the start and end heights."""
    if chute.length() < run_mm:
        return Skip("step")
    return check(PAIRS)

EXAMPLES = [
    Example("top wins", [draw(Chute, "A", geometry=[(0, 0, mm(2001)), (2, 0, mm(0))])],
            fails("A", mm(2001), at=(0, 0)).breaking("top_mm")),
    Example("on the ground", [draw(Chute, "A", geometry=[(0, 0, mm(2000)), (2, 0, mm(0))])],
            fails("A", mm(0), at=(0, 0)).breaking("bottom_mm")),
    Example("both pass", [draw(Chute, "A", geometry=[(0, 0, mm(2000)), (2, 0, mm(1))])]),
    Example("unknown", [draw(Chute, "A", [(0, 0), (1, 0)])], no_verdict("A", "missing_height")),
    Example("one step", [draw(Chute, "A", [(0, 0), (0.2, 0)])]),
]
'''
TOP = "height_at(chute, chute.start())"
BOTTOM = "height_at(chute, chute.end())"


def compile_rule(tmp_path: Path, source: str, side: str | None = None) -> tuple[Loaded, bytes]:
    file = tmp_path / "dual.py"
    file.write_text(source)
    if side is not None:
        file.with_suffix(".toml").write_text(side)
    author = settings.read(file)
    module = ModuleType("dual")
    module.__file__ = str(file)
    exec(compile(source, str(file), "exec", dont_inherit=True), module.__dict__)
    rule = Loaded(module, file, author)
    said, wasm = tmp_path / "dual.json", tmp_path / "dual.wasm"
    said.write_text(rule.said(SCHEMA))
    assert core.command("compile", [str(file), str(said), str(wasm)]) == 0
    return rule, wasm.read_bytes()


@pytest.mark.parametrize(
    "pairs",
    [
        f"{TOP} <= top_mm, {BOTTOM} > bottom_mm",
        f"bottom_mm < {BOTTOM}, top_mm >= {TOP}",
        f"above({BOTTOM}, bottom_mm), at_most({TOP}, top_mm)",
    ],
)
def test_both_endpoints(tmp_path: Path, pairs: str) -> None:
    rule, wasm = compile_rule(tmp_path, SOURCE.replace("PAIRS", pairs))
    assert not check(SCHEMA, rule)
    section = core.rule_section(wasm)
    assert json.loads(section)["format"] == 3
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, section) == [(e.name, []) for e in rule.examples]


@pytest.mark.parametrize("wrong", WRONG, ids=lambda path: path.stem)
def test_failure_before_import(tmp_path: Path, wrong: Path) -> None:
    file = tmp_path / "bad.py"
    source = wrong.read_text()
    file.write_text(source + '\nraise RuntimeError("never execute this rule")\n')
    if side := re.search(r"^# beside it, a .toml file with: (.*)$", source, re.M):
        file.with_suffix(".toml").write_text("" if side[1] == "nothing" else side[1])
    expected = re.search(r"^# line (\d+): (.*)$", source, re.M)
    with pytest.raises(SchemaError) as caught:
        settings.read(file)
    assert expected and str(caught.value) == f"{file}:{expected[1]}: {expected[2]}"
