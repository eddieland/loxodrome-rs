"""Rules of format 4 in both commands: `lox` and `lox-rs`.

They pass, fail or skip without a number, judge pairs or round to a step.
"""

import json
import re
import shutil
import subprocess
import zlib

import pytest

from tests.test_rust_command import LOX, RUST, Pair

pytestmark = pytest.mark.usefixtures("rust_command")

SCHEMA = """
name = "yard"
version = 1
crs = "OGC:CRS84"
limits_by = ["open_top"]

[kind.Bin]
about = "A grain bin."

[kind.Bin.geometry]
holds = "point"
required = true
about = "Centre of the base."

[kind.Bin.level]
holds = "Length"
unit = "mm"
about = "Grain depth."

[kind.Bin.open_top]
holds = "yes or no"
about = "Does it lack a lid?"

[kind.Bin.grain]
holds = "text"
about = "What it holds."
"""

LID = '''from loxodrome.rules import Example, Fail, Length, Pass, Result, Skip, When, draw, fails, mm, no_verdict, rule, setting

from kinds import Bin


@rule("bin.lid", version=1, severity="error", exceptions=[When({"open_top": False}, severity="info")])
def lid(
    bin: Bin, least_mm: Length = setting(mm(100), range=(mm(0), mm(200)), why="A few grains may get wet.")
) -> Result:
    """Is the grain dry?"""
    if bin.level < least_mm:
        return Skip("nearly empty")
    if bin.grain == "":
        return Fail("<b>nobody</b> wrote what “it” holds & since when", at=bin, base=bin)
    return Fail("rain falls in", at=bin) if bin.open_top else Pass()


EXAMPLES = [
    Example("Shut", [draw(Bin, "A", [(0, 0)], level=mm(800), open_top=False, grain="rye")]),
    Example(
        "Open", [draw(Bin, "A", [(0, 0)], level=mm(800), open_top=True, grain="rye")], fails("A", "rain falls in", at=(0, 0))
    ),
    Example("Empty", [draw(Bin, "A", [(0, 0)], level=mm(99))]),
    Example("Unknown", [draw(Bin, "A", [(0, 0)])], no_verdict("A", "missing_value")),
]
'''

PAIRS = '''from loxodrome.rules import Example, Fail, Pass, Result, Skip, draw, fails, m, pairs, rule

from kinds import Bin


@rule("bin.pair", version=2, each=pairs(Bin, within=m(2)), severity="warning")
def pair(bin: Bin, other: Bin) -> Result:
    """Do neighbours hold the same grain?"""
    if bin.grain == "" or other.grain == "":
        return Skip("nobody knows one")
    return Pass() if bin.grain == other.grain else Fail("two kinds of grain", at=bin, other=other)


EXAMPLES = [
    Example(
        "Two kinds",
        [draw(Bin, "A", [(0, 0)], grain="rye"), draw(Bin, "B", [(1, 0)], grain="oats")],
        fails("A@B", "two kinds of grain", at=(0, 0)),
    ),
    Example("One kind", [draw(Bin, "A", [(0, 0)], grain="rye"), draw(Bin, "B", [(1, 0)], grain="rye")]),
]
'''

STEP = '''from loxodrome.rules import AtMost, Example, Length, Result, Skip, check, draw, fails, limit, mm, rule

from kinds import Bin


@rule("bin.step", version=1, severity="warning")
def step(
    bin: Bin,
    max_mm: AtMost[Length] = limit(mm(800), round_to=mm(5), range=(mm(700), mm(900)), why="Room for the lid."),
) -> Result:
    """Is it too full?"""
    if bin.open_top:
        return Skip("no lid to shut")
    return check(bin.level <= max_mm)


EXAMPLES = [
    Example("Rounded", [draw(Bin, "A", [(0, 0)], level=mm(802), open_top=False)]),
    Example("Over", [draw(Bin, "A", [(0, 0)], level=mm(803), open_top=False)], fails("A", mm(805), at=(0, 0))),
]
'''

BINS = [
    {"id": "A", "geometry": [0, 0], "level": 850, "open_top": False, "grain": "rye"},
    {"id": "B", "geometry": [10000, 0], "level": 850, "open_top": True, "grain": "oats"},
    {"id": "C", "geometry": [0, 10000], "level": 50, "open_top": True, "grain": ""},
    {"id": "D", "geometry": [90000, 0], "level": 802, "open_top": False, "grain": ""},
    {"id": "E", "geometry": [190000, 0], "open_top": False, "grain": "rye"},
    {"id": "F", "geometry": [290000, 0], "level": 300, "grain": "rye"},
    {"id": "G", "geometry": [390000, 0], "level": 300, "open_top": False, "grain": "rye"},
]


def _map(*ids: str) -> bytes:
    rows = [row for row in BINS if row["id"] in ids]
    return json.dumps({"crs": "OGC:CRS84", "units": {"bin": {"level": "mm"}}, "bin": rows}).encode()


@pytest.fixture(scope="module")
def yard(tmp_path_factory: pytest.TempPathFactory) -> Pair:
    pair = Pair(tmp_path_factory.mktemp("yard"))
    pair.write("schema.toml", SCHEMA.encode())
    trial = re.sub("def lid", "def trial", LID.replace('"bin.lid", version=1', '"bin.trial", version=1, trial=True'))
    for name, source in {"lid": LID, "pair": PAIRS, "step": STEP, "trial": trial}.items():
        (pair.python / f"rules/{name}.py").parent.mkdir(exist_ok=True)
        (pair.python / f"rules/{name}.py").write_text(source)
    pair.write("map.json", _map(*"ABCDEFG"))
    pair.write("quiet.json", _map("G"))
    pair.write("skips.json", _map("C"))
    pair.write("low.toml", b'["bin.lid"]\nversion = 1\nleast_mm = 0\nwhy = "Every grain counts"\n')
    pair.build()
    return pair


def test_judge_without_a_number(yard: Pair) -> None:
    run = "judge . --map map.json"
    for options in ("", "--text", "--json", "--record-passes", "--jobs 3", "--profile low.toml"):
        for skips in ("", "--record-skips"):
            yard.same(f"{run} {options} {skips}", 4)
            report = json.loads(yard.same(f"--json {run} {options.replace('--text', '')} {skips}", 4))
            assert ("skipped" in report) == ("skipped" in report["tried"]) == bool(skips)
            found = {one["key"]: one for one in report["findings"]}
            assert found["bin.lid/B"]["reason"] == "rain falls in" and "measured" not in found["bin.lid/B"]
            assert found["bin.pair/A@B"]["reason"] == "two kinds of grain"
            assert found["bin.step/A"]["limit"]["round_to"] == 5
    text = yard.same(f"{run} --text --record-skips", 4)
    assert "skipped: bin.pair/A@C: nobody knows one\n" in text and ": rain falls in\n" in text
    # A skip is no finding, and it sets no exit code.
    report = json.loads(yard.same("judge . --map skips.json --record-skips --json", 0))
    assert [one["key"] for one in report["skipped"]] == ["bin.lid/C", "bin.step/C"] and not report["findings"]
    yard.same("judge . --map quiet.json --record-skips", 0)
    # The start of a name is enough if it fits one option.
    yard.same(f"{run} --record-s", 4)
    for form in ("--json judge . --map map.json --record", "--json judge . --map skips.json --rec"):
        for side, program in ((yard.python, LOX), (yard.rust, RUST)):
            assert subprocess.run([program, *form.split()], cwd=side, capture_output=True).returncode == 2
    # Its pages, a file on disk and the environment of an agent.
    for options in ("--limit 1", "--limit 1 --offset 1", "--full", "--spill ."):
        yard.same(f"--json {run} --record-skips {options}", 4)
    page = json.loads(yard.same(f"{run} --record-skips --limit 1", 4))["cli"]["page"]
    assert page["totals"]["skipped"] == 5 and page["totals"]["tried.skipped"] == 1
    yard.same(f"{run} --record-skips --spill . --json", 4)
    assert yard.same(f"{run} --record-skips", 4, CLAUDECODE="1").startswith('{"cli"')


def test_replay_without_a_number(yard: Pair) -> None:
    for name, options in {"plain": "", "skips": "--record-skips", "both": "--record-skips --record-passes"}.items():
        for form in ("", "--text", "--json"):
            yard.same(f"judge . --map map.json {options} {form} --keep {name}.lox", 4)
        for one, other in ((yard.python, yard.rust), (yard.rust, yard.python)):
            shutil.copy(one / f"{name}.lox", other / f"{name}-crossed.lox")
        yard.same(f"replay {name}.lox", 0)
        yard.same(f"--json replay {name}-crossed.lox --jobs 2", 0)
        kept = [
            zlib.decompress((side / f"{name}.lox").read_bytes().partition(b"\n")[2])
            for side in (yard.python, yard.rust)
        ]
        assert all((b'"record_skips":true' in body) == (name != "plain") for body in kept)
