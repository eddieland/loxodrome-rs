"""Compare rule-language text searches with their byte limit in Python."""

import __future__

import sys
from pathlib import Path
from shutil import copy
from types import ModuleType

import pytest
from loxodrome.rules.load import Use, schema_at

from example.judge import judge


def test_literal_searches_check_both_texts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = tmp_path / "roadsigns"
    rules = project / "rules"
    rules.mkdir(parents=True)
    copy("tests/signs/schema.toml", project)
    copy("tests/signs/rules/sign_slow.toml", rules)
    (project / "words.py").write_text('def within(part: str) -> bool:\n    return part in "SLOW"\n')
    (project / "helpers.py").write_text(
        "from roadsigns.nested import prefix\n"
        'def contains(part: str) -> bool:\n    return part in "SLOW"\n'
        "def starts(part: str) -> bool:\n    return prefix(part)\n"
    )
    (project / "nested.py").write_text('def prefix(part: str) -> bool:\n    return "SLOW".startswith(part)\n')
    (rules / "sign_slow.py").write_text(
        '''from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from roadsigns.kinds import Sign
from roadsigns.helpers import contains as includes, starts
from roadsigns.words import within

LABEL = "SLOW"

@rule("sign.slow", version=1, limit=AtMost("maximum"))
def sign_slow(sign: Sign) -> Measured:
    """Check each spelling with a literal or a named constant."""
    words = sign.words
    if sign.part == "inside":
        match = words in "SLOW"
    elif sign.part == "outside":
        match = words not in LABEL
    elif sign.part == "prefix":
        match = LABEL.startswith(words)
    elif sign.part == "suffix":
        match = "SLOW".endswith(words)
    elif sign.part == "helper":
        match = within(words)
    elif sign.part == "imported":
        match = includes(words)
    elif sign.part == "nested":
        match = starts(words)
    else:
        match = words == sign.words and words in [sign.words]
    return Measured(1 if match else 0).at(sign.place())

EXAMPLES = [
    Example("A part", [draw(Sign, "A", [(0, 0)], words="LOW", part="inside")], fails("A", 1, at=(0, 0))),
    Example("No match", [draw(Sign, "A", [(0, 0)], words="GO", part="inside")]),
]
'''
    )
    monkeypatch.chdir(tmp_path)
    schema_at(Path("roadsigns"))
    # An editor can import the file before Use and supply its own future flags.
    path = rules / "sign_slow.py"
    module = ModuleType("roadsigns.rules.sign_slow")
    module.__file__ = str(path)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(compile(path.read_bytes(), str(path), "exec", __future__.annotations.compiler_flag), vars(module))
    use = Use(Path("roadsigns"))
    limit = "🦆" * 1024
    tests = ["helper", "imported", "inside", "nested", "outside", "prefix", "suffix"]
    rows = [{"id": part, "part": part, "words": limit + "!", "geometry": [0, 0]} for part in [*tests, "equal"]]
    rows.append({"id": "boundary", "part": "outside", "words": limit, "geometry": [0, 0]})
    result = judge(use, {"crs": "OGC:CRS84", "sign": rows}, record_passes=True)
    assert result["stopped"] == []
    assert result["passed"] == []
    assert [f["key"] for f in result["findings"]] == ["sign.slow/boundary", "sign.slow/equal"]
    assert [(g["key"], g["reason"], g["about"]) for g in result["gaps"]] == [
        (f"sign.slow/{part}", "cannot_measure", "text over 4096 UTF-8 bytes") for part in tests
    ]
