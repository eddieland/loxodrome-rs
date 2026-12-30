"""Regression tests for the Python and standalone paths through a plain rule."""

import json
import shutil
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
