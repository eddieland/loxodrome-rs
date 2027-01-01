"""Rule folders with unusual imports. Check must agree with judge, and judge with the published wheel."""

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.test_console import OLD_FORM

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
    "hints": Case(
        {
            "shared.py": "from __future__ import annotations\nfrom dataclasses import dataclass\nfrom typing import get_type_hints\n"
            "@dataclass\nclass Lid:\n    level: int\ndef full() -> int:\n    return 800 if get_type_hints(Lid) == {'level': int} else 0"
        },
        "from shared import full",
        "full()",
    ),
    "hyphen": Case({"shared.py": "level = 800"}, filename="bin-fill.py"),
}
CLI = [sys.executable, "-m", "loxodrome.rules.command"]
AFTER = " (after Ruff rewrites the file)"
JUDGE = ["judge", ".", "--map", "map.json", "--json"]


def run(folder: Path, *args: str, tool: list[str] = CLI, code: int = 0) -> str:
    result = subprocess.run([*tool, *args], cwd=folder, capture_output=True, text=True)
    assert result.returncode == code, (tool, result.stderr, result.stdout)
    return result.stdout


def prepare(folder: Path, case: Case, tool: list[str]) -> None:
    folder.mkdir(exist_ok=True)
    run(folder, "init", tool=tool)
    rule = folder / "rules/bin_fill.py"
    examples = rule.read_text()[rule.read_text().index("EXAMPLES =") :]
    text = (OLD_FORM + examples).replace("mm(800)", f"mm({case.example})", 1)
    header, _, definitions = case.imports.partition("\n\n")
    text = header + "\n" + text.replace("@rule(", definitions + "\n@rule(")
    rule.write_text(text.replace("return Measured(bin.level)", case.body))
    if case.filename != rule.name:
        rule.rename(rule.with_name(case.filename))
    for path, content in case.helpers.items():
        (folder / path).parent.mkdir(exist_ok=True, parents=True)
        (folder / path).write_text(content)


def verdicts(folder: Path, tool: list[str] = CLI) -> tuple[dict[str, bool], dict[str, Any]]:
    """What check says of each rule once judge has said the same, and the judge's report."""
    before = {file: file.read_bytes() for file in folder.rglob("*.py")}
    checked = subprocess.run([*tool, "--json", "check", "."], cwd=folder, capture_output=True, text=True)
    assert before == {file: file.read_bytes() for file in before}
    answer = json.loads(checked.stdout)
    said = {rule["id"]: rule["ok"] for rule in answer["rules"]}
    judged = subprocess.run([*tool, *JUDGE], cwd=folder, capture_output=True, text=True)
    report: dict[str, Any] = json.loads(judged.stdout)
    assert said == dict.fromkeys(report["builds"], True) | {stop["rule"]: False for stop in report["stopped"]}
    assert checked.returncode == int(bool(report["stopped"]))
    for stop in report["stopped"]:
        told = [p["message"] for p in answer["cli"]["problems"] if p["file"] == stop["file"]]
        # Check names the author's line, and judge the line in the file that it let Ruff rewrite.
        assert re.sub(r"\d+", "", stop["why"]) in [re.sub(r"\d+", "", m.removesuffix(AFTER)) for m in told], told
    return said, report


def forget(folder: Path) -> None:
    for cache in (".mypy_cache", ".ruff_cache", "target"):
        shutil.rmtree(folder / cache, ignore_errors=True)


@pytest.mark.parametrize("name", CASES)
def test_odd_folder(tmp_path: Path, name: str) -> None:
    """Set LOX_011 to the 0.1.1 executable to compare both runs on fresh folders."""
    case = CASES[name]

    def verdict(folder: Path, tool: list[str]) -> dict[str, Any]:
        prepare(folder, case, tool)
        said, report = verdicts(folder, tool)
        assert said == {"bin.fill": True} and not report.pop("stopped")
        assert "ok    bin.fill" in run(folder, "check", ".", tool=tool)
        del report["builds"]
        for path, content in case.helpers.items():
            assert (folder / path).read_bytes() == content.encode()
        return report

    actual = verdict(tmp_path / "current", CLI)
    if release := os.environ.get("LOX_011"):
        assert actual == verdict(tmp_path / "wheel", [release])


BAD = 'bad: int = "x"\n'
LAZY = {
    "function": "def lid() -> int:\n    from deep import one\n    return one\nlevel = lid()\n",
    "typing": "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from deep import one as one\nlevel = 800\n",
    "script": 'if __name__ == "__main__":\n    import deep as deep\nlevel = 800\n',
}


@pytest.mark.parametrize("bad", ["shared.py", "deep.py"])
@pytest.mark.parametrize("lazy", LAZY)
def test_type_error_after_a_good_run(tmp_path: Path, lazy: str, bad: str) -> None:
    """The type checker follows imports that do not run when the rule loads."""
    prepare(tmp_path, Case({"shared.py": LAZY[lazy], "deep.py": "one = 800\n"}), CLI)
    assert verdicts(tmp_path)[0] == {"bin.fill": True}
    with (tmp_path / bad).open("a") as helper:
        helper.write(BAD)
    for _ in ("warm", "fresh"):
        said, report = verdicts(tmp_path)
        assert said == {"bin.fill": False}
        assert report["stopped"][0]["why"].startswith(f"{bad}:")
        forget(tmp_path)


def test_bad_helper_spares_the_neighbour(tmp_path: Path) -> None:
    prepare(tmp_path, CASES["module"], CLI)
    rule = tmp_path / "rules/bin_fill.py"
    neighbour = rule.read_text().replace("bin.fill", "bin.lid").replace("import shared\n", "")
    rule.with_name("bin_lid.py").write_text(neighbour.replace("shared.level", "800"))
    assert verdicts(tmp_path)[0] == {"bin.fill": True, "bin.lid": True}
    (tmp_path / "shared.py").write_text("level = 800\n" + BAD)
    for _ in ("warm", "fresh"):
        assert verdicts(tmp_path)[0] == {"bin.fill": False, "bin.lid": True}
        forget(tmp_path)


def test_helper_that_sets_another_module(tmp_path: Path) -> None:
    """Python would judge with 900 and the module with 800."""
    prepare(tmp_path, Case({}, "from limits import FULL\nfrom site_ import READY"), CLI)
    rule = tmp_path / "rules/bin_fill.py"
    rule.write_text(
        rule.read_text()
        .replace("level=mm(level)", "level=mm(800)")
        .replace("(bin.level)", "(bin.level if READY and FULL else mm(0))")
    )
    (tmp_path / "limits.py").write_text("FULL = 800\n")
    (tmp_path / "site_.py").write_text("import limits\n\nlimits.FULL = 900\nREADY = True\n")
    for _ in ("fresh", "warm"):
        assert verdicts(tmp_path)[0] == {"bin.fill": False}
    result = subprocess.run([*CLI, "check", "."], cwd=tmp_path, capture_output=True, text=True)
    assert "site_.py:3:7:" in result.stderr


def test_method_uses_bad_helper(tmp_path: Path) -> None:
    prepare(tmp_path, CASES["method"], CLI)
    assert verdicts(tmp_path)[0] == {"bin.fill": True}
    (tmp_path / "shared.py").write_text("# first line\n" + LEVEL.replace("800", "0"))
    assert verdicts(tmp_path)[0] == {"bin.fill": False}
    for command in (["check", "."], JUDGE):
        result = subprocess.run([*CLI, *command], cwd=tmp_path, capture_output=True, text=True)
        assert "shared.py:2:1: leave errors alone" in result.stderr


def test_missing_import_in_script(tmp_path: Path) -> None:
    prepare(tmp_path, CASES["module"], CLI)
    with (tmp_path / "shared.py").open("a") as helper:
        helper.write('\nif __name__ == "__main__":\n    import absent_from_this_project\n')
    said, report = verdicts(tmp_path)
    assert said == {"bin.fill": False} and "import-not-found" in report["stopped"][0]["why"]


# Judge lets Ruff repair these before it loads and compiles the rule.
REPAIRED = {
    "nothing": ("", ""),
    "tabs": ("    ", "\t"),
    "semicolon": ("\n\n@rule(", "\nLEFT = 1; RIGHT = 2\n\n@rule("),
    "twice": ("from kinds import Bin\n", "from kinds import Bin\nfrom kinds import Bin\n"),
    "missing": ("from kinds import Bin\n", "from kinds import Bin\nimport absent_thing  # type: ignore\n"),
    "raises": ("from kinds import Bin\n", "from kinds import Bin\nfrom broken import x\n"),
    "inside": ("    return Measured", "    import os\n    return Measured"),
}


@pytest.mark.parametrize("name", REPAIRED)
def test_ruff_repairs_a_rule_for_judge(tmp_path: Path, name: str) -> None:
    prepare(tmp_path, Case({"broken.py": "x = 1\nassert x == 2\n"}, "", "800"), CLI)
    rule = tmp_path / "rules/bin_fill.py"
    text = rule.read_text().strip() + "\n"
    rule.write_text(text)
    run(tmp_path, *JUDGE, code=4)  # Start from what Ruff leaves.
    rule.write_text(rule.read_text().replace(*REPAIRED[name]))
    text = rule.read_text()
    for _ in ("warm", "fresh"):
        result = subprocess.run([*CLI, "check", "."], cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode == 0 and rule.read_text() == text, result
        assert result.stderr.count("judge will let Ruff rewrite rules/bin_fill.py") == int(name != "nothing"), result
        assert name != "nothing" or not result.stderr
        assert verdicts(tmp_path)[0] == {"bin.fill": True}
        rule.write_text(text)
        forget(tmp_path)


@pytest.mark.parametrize("name", ["nothing", "twice"])
def test_examples_read_files_above_the_project(tmp_path: Path, name: str) -> None:
    project = tmp_path / "town/mill"
    (tmp_path / "town/common").mkdir(parents=True)
    (tmp_path / "town/common/lid.json").write_text("400")
    (tmp_path / "far.json").write_text("400")
    reads = """import json
from pathlib import Path

NEAR = json.loads(Path("../common/lid.json").read_text())
FAR = json.loads((Path(__file__).resolve().parents[3] / "far.json").read_text())
"""
    prepare(project, Case({}, "", "NEAR + FAR"), CLI)
    rule = project / "rules/bin_fill.py"
    text = rule.read_text().replace("\nEXAMPLES", "\n" + reads.partition("\n\n")[2] + "\nEXAMPLES")
    rule.write_text(reads.partition("\n\n")[0] + "\n" + text)
    run(project, *JUDGE, code=4)  # Start from what Ruff leaves.
    rule.write_text(rule.read_text().replace(*REPAIRED[name]))
    assert verdicts(project)[0] == {"bin.fill": True}


@pytest.mark.parametrize("name", ["link beside a parent", "file in rules"])
def test_without_access(tmp_path: Path, name: str) -> None:
    """Judge never opens these, so check must not stop at them when Ruff would change a rule."""
    project, shut = tmp_path / "town/mill", tmp_path / "shut"
    project.parent.mkdir()
    prepare(project, Case({}, "", "800"), CLI)
    run(project, *JUDGE, code=4)  # Start from what Ruff leaves.
    rule = project / "rules/bin_fill.py"
    rule.write_text(rule.read_text().replace(*REPAIRED["twice"]))
    if name == "file in rules":
        shut = project / "rules/notes.txt"
        shut.write_text("private")
    else:
        (shut / "inner").mkdir(parents=True)
        (tmp_path / "town/link").symlink_to(shut / "inner")
    shut.chmod(0)
    try:
        if os.access(shut, os.R_OK):
            pytest.skip("this user can read everything")
        assert verdicts(project)[0] == {"bin.fill": True}
    finally:
        shut.chmod(0o755)


BARE = '''from loxodrome.rules import Example, Fail, Pass, Result, draw, emit, fails, meters, mm, near, rule

from kinds import Bin

COUNT: int = 123


@rule("bin.fill", version=1, severity="warning", reach=meters(2))
def bin_fill(bin: Bin) -> Result:
    """Is a bin nearby too full?"""
    for other in near(Bin, bin, meters(2)):
        emit(other, lambda: Pass() if other.level <= mm(800) else Fail("too full", at=other))
    return


LOW = draw(Bin, "A", [(0, 0)], level=mm(800), open_top=False)
HIGH = draw(Bin, "B", [(1, 0)], level=mm(801), open_top=False)
EXAMPLES = [
    Example("Alone", [LOW]),
    Example("Over", [LOW, HIGH], fails("A@B", "too full", at=(1, 0))),
]
'''


@pytest.mark.parametrize("name", ["nothing", "twice", "tabs"])
def test_bare_return_in_a_file_that_ruff_changes(tmp_path: Path, name: str) -> None:
    """mypy gets a shadow of such a rule, from Ruff's text if that is another one."""
    prepare(tmp_path, Case({}), CLI)
    (tmp_path / "rules/bin_fill.py").write_text(BARE.replace(*REPAIRED[name]))
    for _ in ("warm", "fresh"):
        assert verdicts(tmp_path)[0] == {"bin.fill": True}
        (tmp_path / "rules/bin_fill.py").write_text(BARE.replace(*REPAIRED[name]))
        forget(tmp_path)


# Give settle a save at a known fraction of a second. The CLI still runs
# Ruff, mypy and the compiler with their ordinary caches and clocks.
SAVED = 1_700_000_000
CHECK_AT_SAVE = f"""
from types import SimpleNamespace
from loxodrome.rules import unwritten
from loxodrome.rules.command import main

waits = []
unwritten.time = SimpleNamespace(time=lambda: {SAVED} + 0.25, sleep=waits.append)
code = main()
assert waits == [0.75], waits
raise SystemExit(code)
"""


def check_then_edit(folder: Path, file: Path, good: str, *, shadow: bool) -> None:
    file.write_text(good)
    os.utime(file, (SAVED, SAVED))
    run(folder, "check", ".", tool=[sys.executable, "-c", CHECK_AT_SAVE])
    bad = good.replace("123", '"1"')
    assert good != bad and len(bad) == len(good)
    file.write_text(bad)
    # Real sources advance by exactly one second after settle. For a
    # shadow, even identical source timestamps must not hide changed text.
    next_save = SAVED if shadow else SAVED + 1
    os.utime(file, (next_save, next_save))


@pytest.mark.parametrize("command", [["check", "."], JUDGE])
@pytest.mark.parametrize("name", ["nothing", "twice"])
def test_type_error_of_the_same_size_beside_a_bare_return(tmp_path: Path, name: str, command: list[str]) -> None:
    """The shadow that mypy remembers is new in each run, so its time must come from its text."""
    prepare(tmp_path, Case({}), CLI)
    file = tmp_path / "rules/bin_fill.py"
    good = BARE.replace(*REPAIRED[name])
    file.write_text(good)
    run(tmp_path, "check", ".")
    check_then_edit(tmp_path, file, good, shadow=True)
    for _ in range(2):
        assert "[assignment]" in run(tmp_path, *command, code=1)


@pytest.mark.parametrize("bare", [False, True])
def test_ruff_moves_a_type_ignore(tmp_path: Path, bare: bool) -> None:
    """Judge accepts this rule once, rewrites it, and refuses it from then on."""
    prepare(tmp_path, Case({}, "", "800"), CLI)
    rule = tmp_path / "rules/bin_fill.py"
    helper = '\n\ndef _first(a: int, b: int) -> int:\n    """Take the first."""\n    return a\n\n\n'
    text = (BARE if bare else rule.read_text()) + helper + f'ONE = _first(1, "{"x" * 110}")  # type: ignore[arg-type]\n'
    rule.write_text(text)
    refused = run(tmp_path, "check", ".", code=1)
    assert f"bin_fill.py:{text.count(chr(10))}: error" in refused and AFTER in refused
    assert rule.read_text() == text
    run(tmp_path, *JUDGE, code=4)
    assert "[arg-type]" in run(tmp_path, *JUDGE, code=1)


@pytest.mark.parametrize("command", [["check", "."], JUDGE])
@pytest.mark.parametrize("where", ["rules/bin_fill.py", "shared.py"])
def test_type_error_of_the_same_size_in_the_same_second(tmp_path: Path, where: str, command: list[str]) -> None:
    """mypy keeps only whole seconds. Check must not leave it an answer for the second that still runs."""
    prepare(tmp_path, Case({"shared.py": "level = 800\n"}), CLI)
    file = tmp_path / where
    with file.open("a") as source:
        source.write("\n\nCOUNT: int = 123\n")
    good = file.read_text()
    check_then_edit(tmp_path, file, good, shadow=False)
    for _ in range(2):
        assert "[assignment]" in run(tmp_path, *command, code=1)


def test_read_only_checkout(tmp_path: Path) -> None:
    prepare(tmp_path, Case({}, "", "800"), CLI)
    run(tmp_path, "describe", ".")  # Only kinds.py has to be there.
    folders = [tmp_path, *(folder for folder in tmp_path.rglob("*") if folder.is_dir())]
    try:
        for folder in folders:
            folder.chmod(0o555)
        if os.access(tmp_path, os.W_OK):
            pytest.skip("this user can write everywhere")
        assert "ok    bin.fill" in run(tmp_path, "check", ".")
    finally:
        for folder in folders:
            folder.chmod(0o755)
