"""Regression tests for the Python and standalone paths through a plain rule."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import core
from loxodrome.rules.check import check

from tests.test_plain_build import SCHEMA, compile_rule
from tests.test_settings_decorator import PARK, command

PLAIN = Path("tests/plain/rules")
DEPTH = '''from loxodrome.rules import AtMost, Example, Length, Result, check, draw, limit, mm, rule
from tests.park.kinds import Pit

@rule("pit.depth", version=1, severity="error")
def judge(
    p: Pit,
    depth_mm: AtMost[Length] = limit(mm(500), exact=True, why="Shallow"),
    flags: AtMost[int] = limit(0, why="No alarms"),
) -> Result:
    """Check both the depth and the alarm."""
    alarm = 1
    return check(p.depth <= depth_mm, alarm <= flags)

EXAMPLES = [Example("alarm", [draw(Pit, "P", [(0, 0), (1, 0), (0, 1)], depth=None)])]
'''


def project(tmp_path: Path) -> Path:
    folder = tmp_path / PARK
    (folder / "rules").mkdir(parents=True)
    shutil.copy(PARK / "schema.toml", folder)
    return folder / "rules"


@pytest.mark.parametrize(
    ("source", "problem"),
    [
        (DEPTH, "It can be None"),
        ((PLAIN / "post_load.py").read_text().replace("crowded_at))", "crowded_at), self=post)"), "self is reserved"),
    ],
)
def test_both_hosts_refuse_before_running(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], source: str, problem: str
) -> None:
    file = project(tmp_path) / "bad.py"
    file.write_text(source)
    result = command(tmp_path, "check", PARK, "--text", status=1)
    assert problem in result, result
    # Ask the standalone compiler directly, even though Python refused the rule.
    valid = source.replace("p.depth <=", "mm(123) <=").replace(", self=post", "")
    rule, _ = compile_rule(tmp_path, valid)
    said = tmp_path / "said.json"
    said.write_text(json.dumps(dict(json.loads(rule.said(SCHEMA)), plain_source=core.digest(file.read_bytes()))))
    assert core.command("compile", [str(file), str(said), str(tmp_path / "bad.wasm")]) == 2
    message = capfd.readouterr().err.partition("bad.py:")[2].strip()
    assert problem in message and message in result


@pytest.mark.parametrize("replacement", ["1", "2 - 1"])
def test_standalone_needs_the_matching_declaration(
    tmp_path: Path, capfd: pytest.CaptureFixture[str], replacement: str
) -> None:
    source = (PLAIN / "post_load.py").read_text().replace("limit(2,", "limit(3,")
    _, wasm = compile_rule(tmp_path, source)
    assert "plain_source" not in json.loads(core.rule_section(wasm))
    file, said = tmp_path / "dual.py", tmp_path / "dual.json"
    file.write_text(source.replace("limit(3,", f"limit({replacement},"))
    out = tmp_path / "changed.wasm"
    assert core.command("compile", [str(file), str(said), str(out)]) == 2
    assert "Run `lox said` again" in capfd.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize(
    ("parent", "child", "name", "passing"),
    [("AtMost", "Below", "MAX", 1), ("AtLeast", "Above", "MIN", 3)],
)
def test_legacy_limit_subtypes(tmp_path: Path, parent: str, child: str, name: str, passing: int) -> None:
    """The 0.1.1 relations hold for constants, aliases and parameter defaults under strict mypy."""
    file = project(tmp_path) / "frame_count.py"
    file.with_suffix(".toml").write_text('severity = "warning"\ncrowded_at = 2\nwhy = "Post count"\n')
    file.write_text(f'''from loxodrome.rules import {parent}, {child}, Drawn, Example, Measured as Result, draw, fails, rule
from tests.park.kinds import Frame, Slide

Bound = {parent}
{name}: {parent} = {child}("crowded_at")


@rule("frame.count", version=1, limit={name})
def frame_count(frame: Frame) -> Result:
    """Count the posts of a frame."""
    return Result(frame.written(Frame.posts))


def _frame(count: int) -> Drawn:
    return draw(Slide, "S", [(0, 0), (4, 0)], posts=["P"] * count)


def _passing(bound: Bound = {child}("crowded_at")) -> Example:
    return Example(f"Inside {{bound.name}}", [_frame({passing})])


EXAMPLES = [_passing(), Example("Equality fails", [_frame(2)], fails("S", 2, at=(0, 0)))]
''')
    command(tmp_path, "check", PARK)
    command(tmp_path, "compile", file.relative_to(tmp_path), "--out", "count.wasm")
    wasm = (tmp_path / "count.wasm").read_bytes()
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [("Inside crowded_at", []), ("Equality fails", [])]


def test_legacy_numbers_accept_every_limit(tmp_path: Path) -> None:
    """Each 0.1.1 constructor can supply a named Limit in numbers, including through an import alias."""
    rules = project(tmp_path)
    kinds = ("AtMost", "AtLeast", "Below", "Above", "Band", "Input")
    for kind in kinds:
        file = rules / f"{kind.lower()}.py"
        args = '"extra", "upper"' if kind == "Band" else '"extra"'
        word, read = ("setting", 'n += setting("extra")') if kind == "Input" else ("also", 'also("extra", n)')
        file.write_text(f'''from loxodrome.rules import AtMost, {kind} as Extra, Measured, rule, {word}
from loxodrome.rules.rule import Limit
from tests.park.kinds import Frame

SECOND: Limit = Extra({args})


@rule("frame.{kind.lower()}", version=1, limit=AtMost("max_posts"), numbers=[SECOND])
def count(frame: Frame) -> Measured:
    """Check the post count with a second number."""
    n = frame.written(Frame.posts)
    {read}
    return Measured(n)
''')
        file.with_suffix(".toml").write_text(
            'severity = "warning"\nmax_posts = 3\nwhy = "Posts"\n[numbers]\nextra = {value = 1, why = "Count"}\n'
            + ('upper = {value = 5, why = "Ceiling"}\n' if kind == "Band" else "")
        )
    command(tmp_path, "compile", PARK, "--out", "built")
    assert {p.stem for p in (tmp_path / "built").glob("*.wasm")} == {k.lower() for k in kinds}


@pytest.mark.parametrize(
    ("kind", "right", "wrong"),
    [("AtMost", "<=", "<"), ("Below", "<", "<="), ("AtLeast", ">=", ">"), ("Above", ">", ">=")],
)
def test_plain_limit_keeps_its_sign(tmp_path: Path, kind: str, right: str, wrong: str) -> None:
    file = project(tmp_path) / "frame_count.py"
    file.write_text(f'''from loxodrome.rules import {kind}, Result, check, limit, rule
from tests.park.kinds import Frame

@rule("frame.count", version=1, severity="error")
def frame_count(frame: Frame, cap: {kind}[int] = limit(2, why="Post count")) -> Result:
    """Count the posts of a frame."""
    return check(frame.written(Frame.posts) {wrong} cap)
''')
    result = command(tmp_path, "--json", "compile", file.relative_to(tmp_path), status=1)
    assert f"frame_count.py:7: cap is {kind}, so compare with {right}, not {wrong}" in result
    typed = subprocess.run(
        [sys.executable, "-m", "mypy", "--strict", "--explicit-package-bases", str(file)],
        capture_output=True,
        text=True,
    )
    assert typed.returncode == 1 and f"Unsupported operand types for {wrong} " in typed.stdout, typed.stdout


def test_legacy_measured_alias(tmp_path: Path) -> None:
    file = PARK / "rules/post_load.py"
    source = (
        file.read_text()
        .replace("Measured,", "Measured as Result,")
        .replace("-> Measured:", "-> Result:")
        .replace("return Measured(", "return Result(")
    )
    rule, _ = compile_rule(tmp_path, source, file.with_suffix(".toml").read_text())
    assert not rule.rule.plain
    assert not check(SCHEMA, rule)


def test_bad_profile_stops_only_its_rule(tmp_path: Path) -> None:
    rules = project(tmp_path)
    shutil.copy(PLAIN / "post_pair.py", rules)
    shutil.copy(PARK / "tethers.json", tmp_path)
    (tmp_path / "local.toml").write_text('["post.tether"]\nversion=1\nmax_tether_mm=2001\nwhy="Extend"\n')
    args = ("judge", PARK, "--json", "--map", "tethers.json", "--profile", "local.toml")
    shutil.copy(PLAIN / "post_tether.py", rules)
    plain = json.loads(command(tmp_path, *args, status=1))
    shutil.copy(PARK / "rules/post_tether.py", rules)
    shutil.copy(PARK / "rules/post_tether.toml", rules)
    legacy = json.loads(command(tmp_path, *args, status=1))
    assert plain["stopped"] == legacy["stopped"]
    [stopped] = plain["stopped"]
    assert stopped["rule"] == "post.tether" and "2001" in stopped["why"]
    assert plain["findings"] == legacy["findings"]
    assert plain["findings"][0]["rule"] == "post.pair"


@pytest.mark.parametrize("computed", ["first", "second", None, "imported"])
def test_read_both_signatures_before_import(tmp_path: Path, computed: str | None) -> None:
    file = project(tmp_path) / "shared.py"
    source = """from loxodrome.rules import AtMost, Checked, Result, check, limit, rule
from tests.park.kinds import Post

def computed() -> int:
    with open("ran", "w") as marker:
        marker.write("evaluated")
    return 1

def _answer(n: int, cap: AtMost[int]) -> Checked:
    return check(n <= cap)
"""
    if computed == "imported":
        first = PARK / "rules/post_load.py"
        (file.parent / "a.py").write_text("from tests.park.rules.shared import _answer\n" + first.read_text())
        shutil.copy(first.with_suffix(".toml"), file.parent / "a.toml")
    for name in ("imported",) if computed == "imported" else ("first", "second"):
        value = "computed()" if name == computed else "1"
        source += f'''
@rule("post.{name}", version=1, severity="error")
def {name}(post: Post, cap: AtMost[int] = limit({value}, why="Only one")) -> Result:
    """Count for this post."""
    return _answer(1, cap)
'''
    file.write_text(source)
    result = command(tmp_path, "check", PARK, "--text", status=1)
    assert not (tmp_path / "ran").exists()
    if computed:
        line = source[: source.index("limit(computed()")].count("\n") + 1
        assert f"shared.py:{line}: cap: write the number itself" in result, result
    else:
        line = source[: source.index('@rule("post.second"')].count("\n") + 1
        assert f"shared.py:{line}: move this @rule to its own file" in result, result


def test_guide_examples(tmp_path: Path) -> None:
    guide = Path("docs/plain-checks.md").read_text()
    source = guide.split("```python\n")[1].split("```")[0]
    rule, wasm = compile_rule(tmp_path, source)
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [(e.name, []) for e in rule.examples]


def test_plain_check_and_build_share_the_original_helper(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules import build

    source = (PLAIN / "post_load.py").read_text().replace("count = 0", "count = ZERO")
    (project(tmp_path) / "post_load.py").write_text("from shared.values import ZERO\n" + source)
    monkeypatch.chdir(tmp_path)
    Path("shared").mkdir()
    Path("shared/values.py").write_text("from counter import ZERO as ZERO\n")
    counter = Path("counter.py")
    counter.write_text("import os\nZERO=0\n")
    check_plain = core.check_plain
    checked = []

    def check_once(files: list[tuple[str, str]], kinds: str) -> None:
        check_plain(files, kinds)
        assert dict(files)["counter"] == "import os\nZERO=0\n"
        checked.append(files)
        # Neither Python nor the compiler may reopen a helper after the source check.
        counter.unlink()
        Path("counter").mkdir()
        Path("counter/__init__.py").write_text("raise AssertionError('resolved twice')\n")

    monkeypatch.setattr(core, "check_plain", check_once)
    errors: dict[Path, str] = {}
    use, batch = build.checking(PARK, [], errors)
    assert not errors
    [rule] = use.rules
    assert checked == [rule.inputs]
    assert not check(use.schema, rule)
    assert not build.check(batch, [rule])


def test_imported_plain_rule_checked_before_execution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules.errors import SchemaError
    from loxodrome.rules.load import Use

    rules = project(tmp_path)
    (rules / "first.py").write_text("from tests.park.rules.bad import judge\n")
    (rules / "bad.py").write_text("from pathlib import Path\nWROTE = Path('ran').touch()\n" + DEPTH)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SchemaError, match="It can be None"):
        Use(PARK, PARK / "rules/first.py")
    assert not Path("ran").exists()
