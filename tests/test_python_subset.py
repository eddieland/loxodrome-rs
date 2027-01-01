"""Compile every snippet in the Python subset guide and compare it with Python.

The guide's first block names the values that its rows use. In its tables every code span
under Write, Instead, Snippet or Refused is one snippet. Each becomes a rule of its own, built
with the commands that an author uses, so mypy and Ruff have to accept it too.
"""

import ast
import json
import re
import subprocess
import sys
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from textwrap import dedent
from types import FrameType
from typing import Any
from unittest.mock import patch

import pytest
from loxodrome.rules import Quantity, Thing, core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

PAGE = Path("docs/python/subset.md")
SCHEMA = """name = "park"
version = 1
crs = "OGC:CRS84"

[kind.Post]
about = "A post under a bench."

[kind.Post.geometry]
holds = "point"
required = true
about = "Where it stands."

[kind.Bench]
about = "A bench beside a path."

[kind.Bench.geometry]
holds = "line"
required = true
about = "Along its back."

[kind.Bench.seats]
holds = "whole number"
about = "How many people fit."

[kind.Bench.slope]
holds = "number"
about = "Rise in percent."

[kind.Bench.sign]
holds = "text"
about = "What its sign says."

[kind.Bench.material]
choice = ["wood", "steel"]
about = "What the seat is made of."

[kind.Bench.painted]
holds = "whole number"
may_be_none = true
about = "The year of its last paint. None: never."

[kind.Bench.posts]
links = "Post"
about = "What holds it up."
"""
ROWS = {
    "crs": "OGC:CRS84",
    "post": [{"id": "P", "geometry": [0, 0]}, {"id": "Q", "geometry": [20000, 0]}],
    "bench": [
        {
            "id": "B",
            "geometry": [[0, 0], [20000, 0]],
            "seats": 3,
            "slope": 2.5,
            "sign": "WET PAINT",
            "material": "wood",
            "painted": None,
            "posts": ["P", "Q"],
        }
    ],
}
RULE = '''from __future__ import annotations

{imports}

{top}

@rule("{id}", version=1, limit=AtMost("most_wrong"))
def judge(bench: Bench) -> Measured:
    """Judge one row of the guide."""
    if bench.seats < 2:
        return Measured(bench.seats)
{body}


def _draw(seats: int) -> Drawn:
    # The rule never calls this, so nothing here has to compile.
    values = {{f"{{part}}s": seats for part in {{"seat"}}}}
    return draw(Bench, "B", [(0, 0), (1, 0)], material="wood", **values)


EXAMPLES = [
    Example("The row is not reached", [_draw(0)]),
    Example("A wrong row", [_draw(1)], *[fails("B", one, at=(0, 0)) for one in {{1}}]),
]
'''
SETTINGS = """severity = "warning"
why = "Each row of the guide holds."
most_wrong = 0
range = [0, 1]
"""
#: Where a snippet finds the names that it uses.
IMPORTS = {
    "collections.abc": {"Iterator"},
    "dataclasses": {"dataclass"},
    "math": {"ceil", "floor", "sin", "sqrt"},
    "typing": {"Literal", "NamedTuple"},
    "loxodrome.rules": {"AtMost", "Length", "Links", "Measured", "NoVerdict", "in_order", "meters", "mm", "rule"}
    | {"m", "cm", "deg", "s", "m2", "bearing", "mm_per_m", "pct", "slope"}
    | {"Drawn", "Example", "draw", "fails", "logarithm", "square_root"},
    "{folder}.kinds": {"Bench", "Post"},
    "{folder}.words": {"SPACES", "longest"},
}


@dataclass
class Row:
    """A snippet, and what else its row prints."""

    code: str
    head: tuple[str, ...] = ()
    says: tuple[str, ...] = ()


def _guide() -> tuple[dict[str, str], str, dict[str, list[Row]]]:
    """The named values, the helper file, and the snippets by the heading of their column."""
    text = PAGE.read_text()
    names, words, *blocks = re.findall(r"^```python\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    assert not blocks
    values = {re.split("[ :]", line)[0]: line.split("  #")[0] for line in names.splitlines()}
    rows: dict[str, list[Row]] = {}
    head: list[str] = []
    for line in text.splitlines():
        if not line.startswith("|"):
            head = []
            continue
        cells = [cell.strip().replace(r"\|", "|") for cell in re.split(r"(?<!\\)\|", line)[1:-1]]
        if not head:
            head = cells
        elif not set(line) <= set("|- :"):
            assert len(cells) == len(head), line
            for title, cell in zip(head, cells, strict=True):
                if title in ("Write", "Instead", "Snippet", "Refused"):
                    found = re.findall(r"`([^`]+)`", cell)
                    assert found or title == "Instead", line
                    rows.setdefault(title, []).extend(Row(code, tuple(head), tuple(cells[1:])) for code in found)
    return values, words, rows


VALUES, WORDS, ROWS_OF = _guide()
#: What a sentence of the guide names by one word.
WORKS = {
    "break": "for seat in seats:\n    if seat == 1:\n        break\n    total += seat",
    "continue": "for seat in seats:\n    if seat == 1:\n        continue\n    total += seat",
    "pass": "if count > 2:\n    pass",
}
REFUSED = {
    "try": "try:\n    total = seats[0]\nexcept IndexError:\n    total = 1",
    "with": "with open('sign') as file:\n    total = len(file.read())",
    "del": "del seats[0]",
    "global": "LAST = 0\n\n\ndef _count(x: int) -> None:\n    global LAST\n    LAST = x",
    "match": "match count:\n    case 3:\n        total = 1",
    "yield": "def _each(x: int) -> Iterator[int]:\n    yield x",
    "@dataclass": "@dataclass\nclass _Size:\n    seats: int",
    "def": "def _outer(x: int) -> int:\n    def inner(y: int) -> int:\n        return y\n\n    return inner(x)",
    "else": "while total < 3:\n    total += 1\nelse:\n    total = 9",
}
#: Lines at the top of a file, below a constant that the rule uses.
TOP = {
    "if": "if LAST > 1:\n    OTHER = 2",
    "for": "for one in (1, 2):\n    OTHER = one",
    "try": "try:\n    OTHER = 1\nexcept ValueError:\n    OTHER = 2",
    "assert": "assert LAST == 0",
    "print(…)": "print(LAST)",
}
MAIN = 'LAST = 0\nif __name__ == "__main__":\n    print({"last": LAST})'
#: The value of the guide that a one-line function gets for its type. Any other gets `count`.
GIVES = {"float": "grade", "Bench": "bench", "list[int]": "seats", "str": "sign"} | dict.fromkeys(
    ("Links[Post]", "tuple[Post, ...]"), "posts"
)
GIVES["dict[int, int]"] = "sizes"


def _parts(code: str) -> tuple[str, str]:
    """Lines for the top of the file, and lines for the function. A function or constant is also used."""
    node = ast.parse(code).body[0]
    match node:
        case ast.FunctionDef():
            kinds = [ast.unparse(one.annotation) if one.annotation else "" for one in node.args.args]
            given = [GIVES.get(kind, "count") for kind in kinds]
            return code, f"value = {node.name}({', '.join(given)})"
        case ast.ClassDef():
            return code, f"value = {node.name}(count)"
        case ast.Assign(targets=[ast.Subscript()]):
            return "", code
        case ast.Assign() | ast.AnnAssign() if (names := sorted(_made(code))) and names[0].isupper():
            return code, f"value = {names[0]}"
        case ast.Expr(value=ast.Call(func=ast.Attribute(attr="append" | "sort"))):
            return "", code
        case ast.Expr():
            return "", f"value = {code}"
    return "", code


def _source(folder: str, id: str, code: str, ending: str) -> str:
    """A rule file with the snippet in it and just those values of the guide that it names."""
    top, body = _parts(code)
    used = _names(f"{body}\n{ending}")
    lines = [line for name, line in VALUES.items() if name in used and name not in _made(top)]
    body = "\n".join(f"    {line}" for line in [*lines, *body.splitlines(), *ending.splitlines()])
    known = _names(f"{top}\n{dedent(body)}\nAtMost, Bench, Drawn, Example, Measured, draw, fails, rule")
    imports = [
        f"from {module.format(folder=folder)} import {', '.join(sorted(names & known))}"
        for module, names in IMPORTS.items()
        if names & known
    ]
    return RULE.format(imports="\n".join(imports), id=id, top=top, body=body)


def _names(code: str) -> set[str]:
    return {node.id for node in ast.walk(ast.parse(code)) if isinstance(node, ast.Name)}


def _made(code: str) -> set[str]:
    """Names that the outermost lines give a value."""
    targets = [target for node in ast.parse(code).body if isinstance(node, ast.Assign) for target in node.targets]
    targets += [node.target for node in ast.parse(code).body if isinstance(node, ast.AnnAssign | ast.AugAssign)]
    targets += [node.target for node in ast.walk(ast.parse(code)) if isinstance(node, ast.NamedExpr)]
    return {node.id for target in targets for node in ast.walk(target) if isinstance(node, ast.Name)}


def _key(key: Any) -> str:
    return f"bench.posts[{'PQ'.index(key.id)}]" if isinstance(key, Thing) else repr(key)


def _same(name: str, value: Any) -> list[str]:
    """Conditions that hold only for this value."""
    match value:
        case bool():
            return [name if value else f"not {name}"]
        case int() | float() | str():
            return [f"{name} == {value!r}"]
        case None:
            return [f"{name} is None"]
        case Quantity():
            unit = next(u for u, scale in value.units.items() if scale == 1)
            return [f'{name}.count("{unit}") == {value.count(unit)!r}']
        case Thing():
            return [f"{name} == bench" if value.id == "B" else f"{name} == bench.posts[{'PQ'.index(value.id)}]"]
        case dict():
            inside = [part for key, one in value.items() for part in _same(f"{name}[{_key(key)}]", one)]
            return [f"len({name}) == {len(value)}", *inside]
        case list() | tuple():
            inside = [part for at, one in enumerate(value) for part in _same(f"{name}[{at}]", one)]
            return [f"len({name}) == {len(value)}", *inside]
    raise AssertionError((name, value))


def _in_python(folder: str, codes: list[str]) -> list[tuple[Any, str]]:
    """The answer of each snippet in plain Python, and lines that end a rule by checking all its names.

    For a snippet that stops, give the reason and lines that only read the names.
    """
    ending = "return Measured(0)"
    _project(folder, [_source(folder, f"row.n{at}", code, ending) for at, code in enumerate(codes)])
    use = Use(Path(folder))
    answers: list[tuple[Any, str]] = []

    # Read the locals without inserting Python-only calls into a checked rule.
    def capture(frame: FrameType, event: str, arg: Any) -> None:
        if event == "return" and frame.f_code is one.judge.__code__:
            seen.update(frame.f_locals)

    with closing(Map.of_rows(use.schema, ROWS)) as on:
        for at, code in enumerate(codes):
            one = use.rule(f"row.n{at}")
            seen: dict[str, Any] = {}
            with closing(Judge(use.schema, one)) as judge:
                on.use()
                previous = sys.getprofile()
                try:
                    sys.setprofile(capture)
                    gaps = judge.all().gaps
                except SchemaError as error:
                    answers.append((str(error), _reads(code)))
                    continue
                finally:
                    sys.setprofile(previous)
            if gaps:
                answers.append((gaps[0]["reason"], _reads(code)))
                continue
            # Compare things while the map is still open.
            answers.append((seen.get("value"), _checks(code, seen)))
    return answers


def _lox(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", *args], capture_output=True, text=True, check=False
    )


def _project(folder: str, sources: list[str]) -> None:
    rules = Path(folder, "rules")
    rules.mkdir(parents=True)
    Path(folder, "schema.toml").write_text(SCHEMA)
    Path(folder, "words.py").write_text(WORDS.replace("from kinds", f"from {folder}.kinds"))
    Path(folder, "map.json").write_text(json.dumps(ROWS))
    for at, source in enumerate(sources):
        (rules / f"n{at}.py").write_text(source)
        (rules / f"n{at}.toml").write_text(SETTINGS)


def _checks(code: str, seen: dict[str, Any]) -> str:
    """Return from the rule with 0 only if each name holds what it held in Python."""
    wanted = [part for name in _held(code) for part in _same(name, seen[name])]
    return "\n".join([*(f"if not ({part}):\n    return Measured(1)" for part in wanted), "return Measured(0)"])


def _held(code: str) -> list[str]:
    """Names that hold something after the snippet: its own, and those of the guide that it uses."""
    body = _parts(code)[1]
    return sorted(_made(body) | _names(body) & (VALUES.keys() - {"bench"}))


def _reads(code: str) -> str:
    """Use each name, whatever its type."""
    return f"return Measured({' + '.join([f'len([{name}]) - 1' for name in _held(code)] or '0')})"


def _judge(folder: str) -> dict[str, Any]:
    run = _lox("judge", folder, "--map", f"{folder}/map.json", "--json", "--record-passes")
    assert run.stdout, run.stderr
    report: dict[str, Any] = json.loads(run.stdout)
    report["stderr"] = run.stderr
    return report


def _sentence(start: str) -> set[str]:
    """The words in code in the paragraph that starts so."""
    [found] = re.findall(rf"^{re.escape(start)}.*?(?=\n\n| A `lambda`)", PAGE.read_text(), re.MULTILINE | re.DOTALL)
    return set(re.findall(r"`([^`]+)`", found))


def test_what_builds_agrees_with_python(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _sentence("`break`") == WORKS.keys()
    rows = ROWS_OF["Write"] + ROWS_OF["Instead"] + [Row(code) for code in [*WORKS.values(), "longest(posts)", MAIN]]
    monkeypatch.chdir(tmp_path)
    codes = [row.code for row in rows]
    answers = _in_python("subset_read", codes)
    for row, (answer, _) in zip(rows, answers, strict=True):
        if row.head[1:] == ("Answer",):
            assert str(answer) == row.says[0], row.code
    sources = [
        _source("subset_built", f"row.n{at}", code, ending)
        for at, (code, (_, ending)) in enumerate(zip(codes, answers, strict=True))
    ]
    _project("subset_built", sources)
    report = _judge("subset_built")
    passed = {int(key.removeprefix("row.n").removesuffix("/B")) for key in report["passed"]}
    assert [code for at, code in enumerate(codes) if at not in passed] == [], report["stderr"]


def test_what_stops(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = ROWS_OF["Snippet"]
    monkeypatch.chdir(tmp_path)
    ends = [row for row in rows if row.says[0] != "never ends"]
    for row, (answer, _) in zip(ends, _in_python("subset_stopped", [row.code for row in ends]), strict=True):
        assert row.says[0] in str(answer), row.code
    _project(
        "subset_built",
        [_source("subset_built", f"row.n{at}", row.code, _reads(row.code)) for at, row in enumerate(rows)],
    )
    report = _judge("subset_built")
    assert report["passed"] == report["findings"] == []
    said = {one["rule"]: one["reason"] for one in report["gaps"]} | {
        one["rule"]: one["why"] for one in report["stopped"]
    }
    wrong = [(row.code, said.get(f"row.n{at}")) for at, row in enumerate(rows)]
    assert [(code, why) for (code, why), row in zip(wrong, rows, strict=True) if row.says[1] not in str(why)] == []


def test_what_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    [line] = re.findall(r"^lox-compile: \S+:\d+:\d+: (.*)$", PAGE.read_text(), re.MULTILINE)
    rows = ROWS_OF["Refused"]
    assert line in {row.says[0] for row in rows}
    assert _sentence("Also refused:") == REFUSED.keys()
    assert _sentence("At the top of a file") - {'if __name__ == "__main__":'} == TOP.keys()
    monkeypatch.chdir(tmp_path)
    codes = [row.code for row in rows] + [*REFUSED.values(), *(f"LAST = 0\n{one}" for one in TOP.values())]
    _project(
        "subset_refused",
        [_source("subset_refused", f"row.n{at}", code, _reads(code)) for at, code in enumerate(codes)],
    )
    run = _lox("compile", "subset_refused")
    said = {
        int(at): text
        for at, text in re.findall(
            # The folder can set a file aside at strict type checking.
            # It keeps the compiler's explanation of the same operation.
            r"^(?:lox-compile: |subset_refused/rules/n\d+\.py: set aside: )"
            r"subset_refused/rules/n(\d+)\.py:\d+:\d+: (.*)$",
            run.stderr,
            re.MULTILINE,
        )
    }
    # Ruff and mypy can stop a file before the compiler sees it. Check
    # the guide's compiler message directly for those rejected files.
    for number in re.findall(
        r"^subset_refused/rules/n(\d+)\.py: set aside: .*?(?:F601|var-annotated)", run.stderr, re.M
    ):
        with pytest.raises(ValueError) as error:
            core.check_plain(f"subset_refused/rules/n{number}.py", "subset_refused.kinds")
        said[int(number)] = str(error.value).split(": ", 1)[1]
    wrong = [(row.code, said.get(at)) for at, row in enumerate(rows) if said.get(at) != row.says[0]]
    assert wrong == [], run.stderr
    assert [code for at, code in enumerate(codes) if at not in said] == [], run.stderr


def test_example_helper_can_read_a_shared_table(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    folder = "park_examples"
    source = _source(folder, "row.n0", "SPACES[material]", "return Measured(value)")
    _project(folder, [source.replace("seats for part", 'seats + SPACES["wood"] - 3 for part')])
    [one] = Use(Path(folder)).rules
    assert one.refused is None
    assert len(one.examples) == 2
    assert core.check_source(str(one.file), f"{folder}.kinds")[2] == [
        ((f"{folder}.words", "SPACES"), (f"{folder}.rules.n0", "SPACES"))
    ]


@pytest.mark.parametrize(
    ("folder", "change"),
    [
        ("park_pop", 'OLD = SPACES.pop("wood")'),
        ("park_alias", 'import park_alias.words as w\nOLD = w.SPACES.pop("wood")'),
        (
            "park_replace",
            'import park_replace.words as w\nOLD = w.SPACES.pop("wood")\nw.SPACES = {"wood": 3, "steel": 5}',
        ),
        (
            "park_reload",
            'from importlib import reload\nimport park_reload.words as w\nOLD = w.SPACES.pop("wood")\nreload(w)',
        ),
        ("park_class", 'class _Old:\n    old = SPACES.pop("wood")'),
        ("park_order", 'SPACES["wood"] = SPACES.pop("wood")'),
        ("park_type", 'SPACES["wood"] = 3.0'),
    ],
)
def test_a_neighbour_cannot_change_a_shared_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, folder: str, change: str
) -> None:
    monkeypatch.chdir(tmp_path)
    reader = _source(folder, "row.n0", "SPACES[material]", "return Measured(value)")
    other = _source(folder, "row.n1", "count", "return Measured(value)")
    _project(folder, [reader, f"{other}\nfrom {folder}.words import SPACES\n{change}\n"])
    with pytest.raises(SchemaError, match="SPACES changed while loading"):
        Use(Path(folder))
    errors: dict[Path, str] = {}
    Use.collect(Path(folder), errors)
    assert "SPACES changed while loading" in errors[Path(folder, "rules/n0.py")]


def test_tables_share_one_parse_per_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    folder = "park_tables"
    source = _source(folder, "row.n0", "SPACES[material]", "return Measured(value)")
    source = source.replace("import SPACES", "import SPACES as A, HEIGHTS").replace(
        "SPACES[material]", "A[material] + HEIGHTS[material]"
    )
    _project(folder, [source])
    words = b'SPACES = {"wood": 3}\nHEIGHTS = {"wood": 4}\n'
    Path(folder, "words.py").write_bytes(words)
    with patch("ast.parse", wraps=ast.parse) as parse:
        [one] = Use(Path(folder)).rules
    assert sum(call.args[0] == words for call in parse.call_args_list) == 1
    assert len(core.check_source(str(one.file), f"{folder}.kinds")[2]) == 2
