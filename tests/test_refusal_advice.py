"""Take each refusal at its word: what it says to write is accepted, in every unit."""

import re
from fractions import Fraction
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, settings
from loxodrome.rules.load import Use
from loxodrome.rules.quantities import _BUILTINS

from tests.test_plain_park import build

SCHEMA = """name = "park"
version = 1
crs = "OGC:CRS84"

[quantity.Pace]
about = "How fast somebody walks."
units = { "mm/s" = 1, "m/s" = 1000 }

[quantity.Pull]
about = "How hard a rope pulls. One unit has a capital letter."
units = { N = 1, kN = 1000 }

[kind.Ramp]
about = "An invented ramp in a park."
[kind.Ramp.size]
holds = "number"
about = "A recorded number."
[kind.Ramp.wet]
holds = "yes or no"
about = "It has a gutter."
"""
OWN = {"Pace": {"mm/s": 1, "m/s": 1000}, "Pull": {"N": 1, "kN": 1000}}
LIBRARY = {kind.__name__: dict(kind.units) for kind in _BUILTINS} | {"Height": dict(_BUILTINS[0].units)}
#: Each quantity with each of its units.
ALL = [(kind, unit) for kind, units in (LIBRARY | OWN).items() for unit in units]

RULE = '''from loxodrome.rules import *
from park.kinds import Ramp{own}


@rule("ramp.{word}", version=1, severity="error"{more})
def ramp_size(ramp: Ramp, {given}) -> Result:
    """Is it small enough?"""
    return check({reading} <= {key})


EXAMPLES = [
    Example("At the limit", [draw(Ramp, "R", size=5.0)]),
    Example("Over it", [draw(Ramp, "R", size=6.0)], fails("R", {over})),
]
'''
#: What an author writes, and where the advice stands in the refusal. The advice takes the place of the whole
#: parameter, or of what the second pattern finds in it.
MISTAKES = {
    "no number": ("{key}: AtMost[{of}]", r"Write (.*)$", ""),
    "no limit(…)": ("{key}: AtMost[{of}] = 5", r"write its default as (.*)$", r"5$"),
    "a setting": ('{key}: AtMost[{of}] = setting(5, why="So")', r"so write (.*)$", r"setting.*"),
    "value=": ('{key}: AtMost[{of}] = limit(value=5, why="So")', r"without value=. Write (.*)$", r"limit.*"),
    "an unknown option": (
        '{key}: AtMost[{of}] = limit(5, step=1, why="So")',
        r"no option step. Write (.*)$",
        r"limit.*",
    ),
    "a bare number": ('{key}: AtMost[{of}] = limit(5, exact=True, why="So")', r"its unit: (.*)$", r"5"),
    "a computed one": (
        '{key}: AtMost[{of}] = limit(2 + 3, exact=True, why="So")',
        r"one number such as (.*?) or",
        r"2 \+ 3",
    ),
    "a call": ('{key}: AtMost[{of}] = limit(int(5), exact=True, why="So")', r"such as (.*)$", r"int\(5\)"),
    "not how": (
        '{key}: AtMost[{of}] = limit({five}, exact=False, why="So")',
        r"(round_to=.*?) as an old",
        r"exact=False",
    ),
    "a bare step": ('{key}: AtMost[{of}] = limit({five}, round_to=1, why="So")', r"such as (.*)$", r"(?<==)1"),
    "another step": (
        '{key}: AtMost[{of}] = limit({five}, round_to=Other(1, "x"), why="So")',
        r"Write (.*?), as",
        r"round_to.*x.\)",
    ),
    "another unit": (
        '{key}: AtMost[{of}] = limit(Other(5, "x"), exact=True, why="So")',
        r"of its name, (.*?), because",
        r"Other.*x.\)",
    ),
    "a bare range": (
        '{key}: AtMost[{of}] = limit({five}, exact=True, range=(5, 6), why="So")',
        r"number: (.*)$",
        r"range=.*6\)",
    ),
    "a range of one": (
        '{key}: AtMost[{of}] = limit({five}, exact=True, range=5, why="So")',
        r"write (range=.*?) in round",
        r"range=5",
    ),
}


def suffix(unit: str) -> str:
    return "_" + unit.replace("/", "_per_").lower()


def name(unit: str) -> str:
    return f"max_size{suffix(unit)}"


def written(of: str, unit: str, count: int) -> str:
    """Every quantity can be written so, also where a unit has no word."""
    return f'{"Length" if of == "Height" else of}({count}, "{unit}")'


def filled(advice: str) -> str:
    """The open places of the advice, a 5 for a number, or 5 and 6 for the two ends of a range."""
    advice = advice.replace('why="…"', 'why="So"')
    return advice.replace("…", "5", 1).replace("…", "6") if "range=(" in advice else advice.replace("…", "5")


def rule(given: str, key: str, of: str, unit: str, more: str = "") -> str:
    reading = f'Height(Length(ramp.size, "{unit}"))' if of == "Height" else f'{of}(ramp.size, "{unit}")'
    word, own = re.sub(r"\W", "_", f"{of}_{unit}").lower(), f", {of}" if of in OWN else ""
    source = RULE.format(
        own=own, word=word, more=more, given=given, key=key, reading=reading, over=written(of, unit, 6)
    )
    names = {
        "mm",
        "AtMost",
        "Example",
        "draw",
        "fails",
        "Height",
        "Length",
        "Result",
        "When",
        "check",
        "limit",
        "rule",
        "um",
    }
    names |= {of} - OWN.keys() | set(re.findall(r"\b([a-z0-9_]+)\(\d", given + more)) - {"int"}
    return source.replace("import *", f"import {', '.join(sorted(names - {'range'}))}")


@pytest.fixture(scope="module")
def park(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("advice") / "park"
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text(SCHEMA)
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(folder.parent)
        Use(Path("park"))
    assert (folder / "kinds.py").is_file()
    return folder


def refusal(file: Path, source: str) -> str:
    """The words without the place. Empty if nothing is wrong."""
    file.write_text(source)
    try:
        settings.read(file)
    except SchemaError as error:
        return re.sub(r"^.*?\.py:\d+: ", "", str(error))
    return ""


@pytest.mark.parametrize("mistake", MISTAKES)
def test_the_advice_is_accepted(park: Path, mistake: str) -> None:
    pattern, where, place = MISTAKES[mistake]
    for of, unit in ALL:
        key = name(unit)
        given = pattern.format(key=key, of=of, five=written(of, unit, 5))
        file = park / "rules/some.py"
        said = refusal(file, rule(given, key, of, unit))
        found = re.search(where, said)
        assert found, (of, unit, said)
        start, end = (re.search(place, given) or re.match(".*", given)).span() if place else (0, len(given))  # type: ignore[union-attr]
        better = given[:start] + filled(found[1]) + given[end:]
        assert not refusal(file, rule(better, key, of, unit)), (of, unit, said, better)
        file.unlink()


def test_an_old_rule_is_told_its_parameters_and_they_build(park: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every unit once through the compiler too."""
    monkeypatch.chdir(park.parent)
    monkeypatch.syspath_prepend(str(park.parent))
    for i, (of, unit) in enumerate(ALL):
        if of == "Height":
            continue
        key = name(unit)
        file = park / f"rules/built_{i}.py"
        limit = f'limit=AtMost("{key}", {of}, value=5, range=(4, 6), why="So")'
        said = refusal(file, rule(f"{key}: AtMost[{of}] = {written(of, unit, 5)}", key, of, unit, f", {limit}"))
        _, _, given = said.partition("give the rule ")
        assert given and not refusal(file, rule(given, key, of, unit)), (said, given)
    out = park.parent / "wasm"
    out.mkdir()
    build(Use(Path("park")), out)
    for file in (park / "rules").glob("built_*.py"):
        file.unlink()


def test_an_exception_in_another_unit(park: Path) -> None:
    """The advice converts the number, or leaves it open where it is not whole."""
    file = park / "rules/some.py"
    for of, unit in ALL:
        units = (LIBRARY | OWN)[of]
        for other in units:
            key = name(unit)
            given = f'{key}: AtMost[{of}] = limit({written(of, unit, 5)}, exact=True, why="So")'
            change = f"limits={{{key!r}: {written(of, other, 1000)}}}"
            more = f', exceptions=[When({{"wet": True}}, {change})]'
            said = refusal(file, rule(given, key, of, unit, more))
            assert bool(said) == (unit != other), said
            if not said:
                continue
            advice = said.partition("the limit's own: ")[2]
            exact = Fraction(1000) * Fraction(units[other]) / Fraction(units[unit])
            assert ("…" in advice) == (exact.denominator != 1) and (str(exact) in advice or "…" in advice), said
            assert not refusal(file, rule(given, key, of, unit, more.replace(written(of, other, 1000), filled(advice))))
    file.unlink()


def test_a_name_without_a_unit(park: Path) -> None:
    file = park / "rules/some.py"
    for of, unit in ALL:
        for given in (written(of, unit, 5), f"limit({written(of, unit, 5)}, exact=True, why='So')"):
            said = refusal(file, rule(f"max_size: AtMost[{of}] = {given}", "max_size", of, unit))
            assert "its name has to end in the unit" in said and suffix(unit) in said, said
    file.unlink()


def test_a_limit_that_leaves_its_number_to_a_file(park: Path) -> None:
    file = park / "rules/some.py"
    for of, unit in ALL:
        key = name(unit)
        file.with_suffix(".toml").write_text(f'{key} = 5\nwhy = "So"\n')
        given = f'{key}: AtMost[{of}] = limit({written(of, unit, 5)}, exact=True, why="So")'
        said = refusal(file, rule(given, key, of, unit).replace(', severity="error"', ""))
        found = re.search(r"write (limit\(.*\)) and leave", said)
        assert found, said
        better = f"{key}: AtMost[{of}] = {found[1]}"
        assert not refusal(file, rule(better, key, of, unit).replace(', severity="error"', "")), said
    file.unlink()
    file.with_suffix(".toml").unlink()


@pytest.mark.parametrize(("of", "unit"), [("Length", "mm"), ("Length", "ft"), ("Speed", "m/s"), ("Pull", "kN")])
def test_an_example_with_a_reason_for_a_reading(
    park: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, of: str, unit: str
) -> None:
    monkeypatch.chdir(park.parent)
    monkeypatch.syspath_prepend(str(park.parent))
    key = name(unit)
    wrong, right = (park / "rules" / f"{of}{suffix(unit)}_{side}.py" for side in ("wrong", "right"))
    source = rule(f'{key}: AtMost[{of}] = limit({written(of, unit, 5)}, exact=True, why="So")', key, of, unit)
    wrong.write_text(source.replace(f'fails("R", {written(of, unit, 6)})', 'fails("R", "too big")'))
    with pytest.raises(ValueError, match="so expect the reading") as refused:
        build(Use(Path("park")), tmp_path)
    found = re.search(r"such as (fails.*) for ", str(refused.value))
    assert found, refused.value
    wrong.unlink()
    right.write_text(source.replace(f'fails("R", {written(of, unit, 6)})', found[1].replace("3", "6")))
    build(Use(Path("park")), tmp_path)
    right.unlink()
