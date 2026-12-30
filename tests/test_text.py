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
    project = tmp_path / "park_notices"
    rules = project / "rules"
    rules.mkdir(parents=True)
    copy("tests/notices/schema.toml", project)
    (project / "words.py").write_text('def within(part: str) -> bool:\n    return part in "SLOW"\n')
    (project / "helpers.py").write_text(
        "from park_notices.nested import prefix\n"
        'def contains(part: str) -> bool:\n    return part in "SLOW"\n'
        "def starts(part: str) -> bool:\n    return prefix(part)\n"
    )
    (project / "nested.py").write_text('def prefix(part: str) -> bool:\n    return "SLOW".startswith(part)\n')
    (rules / "notice_slow.py").write_text(
        '''from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from park_notices.kinds import Notice
from park_notices.helpers import contains as includes, starts
from park_notices.words import within

LABEL = "SLOW"

@rule(
    "notice.slow",
    version=1,
    severity="warning",
    limit=AtMost("maximum", value=0, why="Review every match."),
)
def notice_slow(notice: Notice) -> Measured:
    """Check each spelling with a literal or a named constant."""
    words = notice.words
    if notice.part == "inside":
        match = words in "SLOW"
    elif notice.part == "outside":
        match = words not in LABEL
    elif notice.part == "prefix":
        match = LABEL.startswith(words)
    elif notice.part == "suffix":
        match = "SLOW".endswith(words)
    elif notice.part == "helper":
        match = within(words)
    elif notice.part == "imported":
        match = includes(words)
    elif notice.part == "nested":
        match = starts(words)
    else:
        match = words == notice.words and words in [notice.words]
    return Measured(1 if match else 0).at(notice.place())

EXAMPLES = [
    Example("A part", [draw(Notice, "A", [(0, 0)], words="LOW", part="inside")], fails("A", 1, at=(0, 0))),
    Example("No match", [draw(Notice, "A", [(0, 0)], words="GO", part="inside")]),
]
'''
    )
    monkeypatch.chdir(tmp_path)
    schema_at(Path("park_notices"))
    # An editor can import the file before Use and supply its own future flags.
    path = rules / "notice_slow.py"
    module = ModuleType("park_notices.rules.notice_slow")
    module.__file__ = str(path)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(compile(path.read_bytes(), str(path), "exec", __future__.annotations.compiler_flag), vars(module))
    use = Use(Path("park_notices"))
    limit = "🦆" * 1024
    tests = ["helper", "imported", "inside", "nested", "outside", "prefix", "suffix"]
    rows = [{"id": part, "part": part, "words": limit + "!", "geometry": [0, 0]} for part in [*tests, "equal"]]
    rows.append({"id": "boundary", "part": "outside", "words": limit, "geometry": [0, 0]})
    result = judge(use, {"crs": "OGC:CRS84", "notice": rows}, record_passes=True)
    assert result["stopped"] == []
    assert result["passed"] == []
    assert [f["key"] for f in result["findings"]] == ["notice.slow/boundary", "notice.slow/equal"]
    assert [(g["key"], g["reason"], g["about"]) for g in result["gaps"]] == [
        (f"notice.slow/{part}", "cannot_measure", "text over 4096 UTF-8 bytes") for part in tests
    ]
