"""Compare complete reports with the published wheel on valid Python projects."""

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

LEVEL = 'try:\n    level = int("800")\nexcept ValueError:\n    level = 0\n'
DEPTH = '''
class Depth(Quantity):
    """Depth from the rim."""

    units = {"mm": 1}
'''
METHOD = (
    DEPTH
    + '''
    def read(self) -> Length:
        """Read the marked depth."""
        return mm(self.count("mm") + level)
'''
)
DEEP = (
    "from loxodrome.rules import Quantity\nfrom kinds import Bin\n"
    + DEPTH
    + """
def deep(bin: Bin) -> Depth:
    return Depth(bin.level.count("mm"), "mm")
"""
)
CACHE = """
@cache
def _lid() -> int:
    return level
"""


@dataclass
class Case:
    helpers: dict[str, str]
    imports: str = "from shared import level"
    example: str = "level"
    body: str = "return Measured(bin.level)"
    filename: str = "bin_fill.py"


CASES = {
    "method": Case(
        {"shared.py": "level = 0"},
        "from shared import level\nfrom loxodrome.rules import Quantity\n" + METHOD,
        "800",
        'return Measured(Depth(bin.level.count("mm"), "mm").read())',
    ),
    "decorated": Case(
        {"shared/__init__.py": LEVEL}, "from functools import cache\nfrom shared import level\n" + CACHE, "_lid()"
    ),
    "script": Case(
        {
            "shared.py": 'if __name__ == "__main__":\n    import matplotlib  # type: ignore[import-not-found]\nlevel = 800'
        }
    ),
    "typing": Case(
        {
            "shared.py": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from _typeshed import SupportsRead\nlevel = 800"
        }
    ),
    "long": Case({"shared.py": 'label = "' + "x" * 140 + '"\nlevel = 800'}),
    "export": Case({"shared/__init__.py": "from .deep import kept\nlevel = 800", "shared/deep.py": "kept = 1"}),
    "side-effect": Case(
        {
            "shared.py": "import fill\nfrom state import levels\nlevel = levels[0]",
            "fill.py": "from state import levels\nlevels.append(800)",
            "state.py": "levels: list[int] = []",
        }
    ),
    "annotation": Case(
        {"shared.py": DEEP, "lib.py": "from shared import Depth as Depth"},
        "from __future__ import annotations\nfrom lib import Depth\nfrom shared import deep",
        "800",
        'd: Depth = deep(bin)\n    return Measured(mm(d.count("mm")))',
    ),
    "example": Case({"shared/__init__.py": LEVEL}),
    "local": Case({"shared/__init__.py": LEVEL}, body="level = bin.level\n    return Measured(level)"),
    "indirect": Case({"shared/__init__.py": LEVEL}, "from shared import level\n\nLID = level", "LID"),
    "package": Case({"shared/__init__.py": "", "shared/values.py": LEVEL}, "from shared import values", "values.level"),
    "self-export": Case(
        {"shared/__init__.py": "from . import values as values", "shared/values.py": "level = 800"},
        "from shared import values",
        "values.level",
    ),
    "namespace": Case({"shared/values.py": LEVEL}, "from shared import values", "values.level"),
    "alias": Case({"shared/values.py": "level = 800"}, "from shared.values import level as mark", "mark"),
    "both": Case({"shared.py": "level = 200", "shared/__init__.py": "level = 800"}),
    "dynamic": Case(
        {"shared.py": "level = 800"}, "from importlib import import_module", 'import_module("shared").level'
    ),
    "chain": Case({"shared.py": "from other import level as level", "other.py": "level = 800"}),
    "module": Case({"shared.py": "level = 800"}, "import shared", "shared.level"),
    "nested": Case({"shared/values.py": "level = 800"}, "import shared.values as marks", "marks.level"),
    "attribute": Case({"shared/__init__.py": "level = 800", "shared/level.py": "raise AssertionError()"}),
    "dead": Case(
        {"shared/__init__.py": "level = 800\nif False:\n    import broken", "broken.py": "raise AssertionError()"}
    ),
    "uncalled": Case(
        {"shared.py": "def unused() -> None:\n    import broken\nlevel = 800", "broken.py": "raise AssertionError()"}
    ),
    "call": Case({"shared.py": "def lid() -> int:\n    return 800\nlevel = lid()"}),
    "relative": Case({"shared/__init__.py": "from .more import level as level", "shared/more.py": "level = 800"}),
    "unicode": Case({"shared.py": "level: int = 800\n# café"}),
    "hyphen": Case({"shared.py": "level = 800"}, filename="bin-fill.py"),
}
CLI = [sys.executable, "-m", "loxodrome.rules.command"]


def run(folder: Path, *args: str, tool: list[str] = CLI, code: int = 0) -> str:
    result = subprocess.run([*tool, *args], cwd=folder, capture_output=True, text=True)
    assert result.returncode == code, (tool, result.stderr, result.stdout)
    return result.stdout


def prepare(folder: Path, case: Case, tool: list[str]) -> None:
    folder.mkdir(exist_ok=True)
    run(folder, "init", tool=tool)
    rule = folder / "rules/bin_fill.py"
    text = rule.read_text().replace("mm(800)", f"mm({case.example})", 1)
    header, _, definitions = case.imports.partition("\n\n")
    text = header + "\n" + text.replace("@rule(", definitions + "\n@rule(")
    rule.write_text(text.replace("return Measured(bin.level)", case.body))
    if case.filename != rule.name:
        rule.rename(rule.with_name(case.filename))
    for path, content in case.helpers.items():
        (folder / path).parent.mkdir(exist_ok=True, parents=True)
        (folder / path).write_text(content)


@pytest.mark.parametrize("name", CASES)
def test_odd_folder(tmp_path: Path, name: str) -> None:
    """Set LOX_011 to the 0.1.1 executable to compare both runs on fresh folders."""
    case = CASES[name]

    def verdict(folder: Path, tool: list[str]) -> dict[str, Any]:
        prepare(folder, case, tool)
        assert "ok    bin.fill" in run(folder, "check", ".", tool=tool)
        report: dict[str, Any] = json.loads(run(folder, "judge", ".", "--map", "map.json", "--json", tool=tool, code=4))
        assert not report.pop("stopped")
        assert list(report.pop("builds")) == ["bin.fill"]
        for path, content in case.helpers.items():
            assert (folder / path).read_bytes() == content.encode()
        return report

    actual = verdict(tmp_path / "current", CLI)
    if release := os.environ.get("LOX_011"):
        assert actual == verdict(tmp_path / "wheel", [release])


def test_method_uses_bad_helper(tmp_path: Path) -> None:
    prepare(tmp_path, CASES["method"], CLI)
    (tmp_path / "shared.py").write_text("# first line\n" + LEVEL.replace("800", "0"))
    expected = "shared.py:2:1: leave errors alone"
    assert expected in run(tmp_path, "check", ".", code=1)
    [stop] = json.loads(run(tmp_path, "judge", ".", "--map", "map.json", "--json", code=1))["stopped"]
    assert expected in stop["why"]


def test_missing_import_in_script(tmp_path: Path) -> None:
    prepare(tmp_path, CASES["module"], CLI)
    block = '\nif __name__ == "__main__":\n    import matplotlib\n'
    for file in (tmp_path / "rules/bin_fill.py", tmp_path / "shared.py"):
        file.write_text(file.read_text() + block)
    assert "ok    bin.fill" in run(tmp_path, "check", ".")
    assert not json.loads(run(tmp_path, "judge", ".", "--map", "map.json", "--json", code=4))["stopped"]
    helper = tmp_path / "shared.py"
    helper.write_text(helper.read_text() + 'bad: int = "x"\n')
    assert "assignment" in run(tmp_path, "check", ".", code=1)
    helper.write_text("import absent_from_this_project\nlevel = 800\n")
    assert "No module named" in run(tmp_path, "check", ".", code=1)
