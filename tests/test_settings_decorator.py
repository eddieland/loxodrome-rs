"""The source location changes. The declaration and example answers must stay put."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import core, expectations, settings
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.report import read_snapshot
from loxodrome.rules.upgrade import run

PARK = Path("tests/park")


def park(tmp_path: Path, name: str) -> Path:
    folder = tmp_path / PARK
    (folder / "rules").mkdir(parents=True)
    shutil.copy(PARK / "schema.toml", folder)
    for suffix in [".py", ".toml"]:
        shutil.copy(PARK / "rules" / (name + suffix), folder / "rules")
    return folder / "rules" / (name + ".py")


def test_file_is_supported_and_a_missing_value_still_fails(tmp_path: Path) -> None:
    file = park(tmp_path, "post_tether")
    args = [sys.executable, "-m", "loxodrome.rules.command", "check", str(PARK)]
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True, check=True)
    assert "ok    post.tether" in result.stdout and not result.stderr
    file.with_suffix(".toml").unlink()
    wrong = command(tmp_path, "check", PARK, status=1)
    assert "max_tether_mm" in wrong and "value=" in wrong and "post_tether.toml" in wrong


def test_upgrade_keeps_comments(tmp_path: Path) -> None:
    file = park(tmp_path, "post_tether")
    side = file.with_suffix(".toml")
    before = b'raise RuntimeError("do not import")\r\n' + file.read_bytes().replace(b"\n", b"\r\n")
    text = '# "A"\nseverity = "error" # Safety\nmax_tether_mm = 1500\nwhy = "Rope #3"\n'
    file.write_bytes(before)
    side.write_text(text)
    cmd = [sys.executable, "-m", "loxodrome.rules.command", "upgrade", str(file.parents[1]), "--settings"]
    ordinary = subprocess.run([*cmd[:-1], "--write"], check=True, capture_output=True)
    assert b"settings" not in ordinary.stdout + ordinary.stderr
    assert file.read_bytes() == before and side.read_text() == text
    preview = subprocess.check_output(cmd)
    assert b"+# Safety" in preview and b"+++ /dev/null" in preview
    assert file.read_bytes() == before and side.read_text() == text
    assert subprocess.check_output([*cmd, "--write"]) == preview
    assert not side.exists() and not subprocess.check_output(cmd)
    assert b'# "A"\r\n# Safety\r\n' in file.read_bytes()
    assert 'why = "Rope #3"' in settings.read(file).text
    assert "exact=True" in file.read_text()
    assert expectations.rules(file.parents[1]) == [file]


def test_upgrade_protects_shared_files_and_links(tmp_path: Path) -> None:
    first = park(tmp_path, "chute_band")
    sibling = first.with_suffix(".ts")
    sibling.write_text("// Another reader")
    folder = first.parents[1]
    run(folder, True, True)
    assert first.with_suffix(".toml").is_file()
    sibling.unlink()
    other = first.with_name("z.py")
    other.write_text("")
    other.with_suffix(".toml").symlink_to(first.with_suffix(".toml"))
    with pytest.raises(SchemaError, match="symbolic link"):
        run(folder, True, True)
    assert first.with_suffix(".toml").is_file()


@pytest.mark.parametrize("name", ["post_tether", "chute_run", "chute_band", "net_tested", "post_passage", "post_clear"])
def test_same_declaration(tmp_path: Path, name: str) -> None:
    file = park(tmp_path, name)
    folder = file.parents[1]
    run(folder, True, True)
    original = Use(PARK, PARK / "rules" / file.name)
    rule = original.rules[0]
    before = rule.said(original.schema)
    after = settings.read(file).fill(original.schema.layout, before)
    assert json.loads(after) == json.loads(before)
    # Even an empty side file competes. Both paths must survive the CLI.
    file.with_suffix(".toml").touch()
    out = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "check", PARK], cwd=tmp_path, capture_output=True, text=True
    )
    assert out.returncode and file.name in out.stdout and file.with_suffix(".toml").name in out.stdout


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('severity="error"', 'severity="urgent"'),
        ('"max_end_mm": 450', '"max_edn_mm": 450'),
        ('"min_run_mm"', '"min_run_miles"'),
        ('"has_rail": True', '"has_raill": True'),
        ('limits={"max_end_mm": 450}', 'severity="oops"'),
        ('"max_start_mm"', '"max_start_furlongs"'),
    ],
)
def test_names_units_and_severity_at_source(tmp_path: Path, old: str, new: str) -> None:
    file = park(tmp_path, "chute_run")
    run(file.parents[1], True, True)
    code = file.read_text().replace(old, new, 1)
    line = code[: code.index(new)].count("\n") + 1
    file.write_text(code)
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "check", PARK], cwd=tmp_path, text=True, capture_output=True
    )
    assert result.returncode and f"{file.name}:{line}:" in result.stdout, result


def test_only_unambiguous_literals_move(tmp_path: Path) -> None:
    file = park(tmp_path, "frame_posts")
    side = file.with_suffix(".toml")
    original = file.read_bytes()
    text = side.read_text()
    side.write_text(text + "misspelled = 12\n")
    with pytest.raises(SchemaError, match="cannot represent"):
        run(file.parents[1], True, True)
    assert file.read_bytes() == original and side.is_file()
    side.write_text(text)
    run(file.parents[1], True, True)
    raw = file.read_text()
    declared = settings.read(file)
    constant = "COUNT = 2\n" + raw.replace("value=2", "value=COUNT")
    file.write_text(constant)
    assert settings.read(file).text == declared.text
    assert settings.read(file).code != settings.read(file, constant.replace("COUNT = 2", "COUNT = 3").encode()).code
    assert declared.code == settings.read(file, raw.replace("value=2", "value=30").encode()).code
    with pytest.raises(SchemaError, match="literal"):
        settings.read(file, constant.replace("COUNT = 2", "from helpers import COUNT").encode())
    with pytest.raises(SchemaError, match="literal"):
        settings.read(file, constant.replace("COUNT = 2", "COUNT = int(2)").encode())


def test_watch_changes_just_the_settings(tmp_path: Path) -> None:
    from tests.test_watch import MAP, RULE, SETTINGS, comparable, full, limit, watching

    file = park(tmp_path, "post_clear")
    shutil.copy(MAP, tmp_path / MAP)
    (tmp_path / SETTINGS).write_text(limit(1100))
    run(file.parents[1], True, True)
    with watching(tmp_path, RULE) as answer:
        first = answer()
        initial = file.read_text()
        file.write_text(initial.replace("1100", "1250"))
        changed = answer()
        assert first["calls"] > 0 and changed["calls"] == 0
        assert comparable(changed["judge"]) == comparable(full(tmp_path))
        builds = [step["judge"]["builds"]["post.clear"] for step in (first, changed)]
        assert builds[0]["module"] == builds[1]["module"] and builds[0]["source"] != builds[1]["source"]
        file.write_text(initial.replace('"error"', '"bad"'))
        assert "severity" in answer()["build"]["error"]
        file.write_text(initial)
        assert answer()["judge"]["findings"] == first["judge"]["findings"]
        (tmp_path / SETTINGS).touch()
        error = answer()["build"]["error"]
        assert str(RULE) in error and str(SETTINGS) in error
        (tmp_path / SETTINGS).unlink()
        assert not answer()["diff"]
        file.write_text(initial.replace("version=5", "version=6"))
        assert answer()["judge"]["builds"]["post.clear"]["version"] == 6


def test_an_older_override_beside_wasm_still_applies(tmp_path: Path) -> None:
    import os

    file = park(tmp_path, "post_tether")
    side = file.with_suffix(".toml")
    raised = side.read_text().replace("1500", "1501")
    run(file.parents[1], True, True)
    wasm = tmp_path / "tether.wasm"
    subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "compile", str(file.relative_to(tmp_path)), "--out", wasm],
        cwd=tmp_path,
        check=True,
    )
    args = [str(tmp_path / "schema.json"), str(PARK / "tethers.json"), str(wasm)]
    before = json.loads(core.judge_files(args, {}, True))
    assert len(before["findings"]) == 1 and len(before["passed"]) == 2
    override = wasm.with_suffix(".toml")
    override.write_text(raised)
    os.utime(override, (1, 1))
    after = json.loads(core.judge_files(args, {}, True))
    assert before["builds"] == after["builds"]
    assert not after["stopped"] and not after["findings"] and len(after["passed"]) == 3


def test_computed_defaults_are_refused_before_import(tmp_path: Path) -> None:
    file = park(tmp_path, "frame_posts")
    run(file.parents[1], True, True)
    file.write_text("from missing import DEFAULT\n" + file.read_text().replace("value=2", "value=DEFAULT+1"))
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "check", PARK], cwd=tmp_path, text=True, capture_output=True
    )
    assert result.returncode and "local uppercase literal constant" in result.stdout


def test_migration_changes_positions_but_keeps_the_rule_section(tmp_path: Path) -> None:
    file = park(tmp_path, "chute_band")
    program = [sys.executable, "-m", "loxodrome.rules.command", "compile", str(file.relative_to(tmp_path)), "--out"]
    subprocess.run([*program, "before.wasm"], cwd=tmp_path, check=True)
    run(file.parents[1], True, True)
    subprocess.run([*program, "after.wasm"], cwd=tmp_path, check=True)
    before, after = ((tmp_path / name).read_bytes() for name in ("before.wasm", "after.wasm"))
    assert core.digest(before) != core.digest(after)
    assert core.rule_section(before) == core.rule_section(after)


def command(folder: Path, *args: str | Path, status: int = 0) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", *args], cwd=folder, text=True, capture_output=True
    )
    assert result.returncode == status, result.stdout + result.stderr
    return result.stdout


@pytest.fixture
def tether(tmp_path: Path) -> Path:
    file = park(tmp_path, "post_tether")
    shutil.copy(PARK / "tethers.json", file.parents[1])
    run(file.parents[1], True, True)
    return file


MAP = ("--map", PARK / "tethers.json")


def test_numbers_guide(tmp_path: Path) -> None:
    file = park(tmp_path, "chute_run")
    file.with_suffix(".toml").unlink()
    guide = Path("docs/numbers.md").read_text().split("## Write the code")[1]
    file.write_text(guide.split("```python\n")[1].split("```")[0])
    assert "chute.run: 6 examples" in command(tmp_path, "check", PARK)


def test_check_uses_examples_at_the_declared_limit(tmp_path: Path, tether: Path) -> None:
    assert "ok    post.tether" in command(tmp_path, "check", PARK)
    tether.write_text(tether.read_text().replace("value=1500", "value=1501"))
    assert "Just long" in command(tmp_path, "check", PARK, status=1)


def test_judge_and_profile(tmp_path: Path, tether: Path) -> None:
    args = ("judge", PARK, *MAP, "--json", "--record-passes")
    first = json.loads(command(tmp_path, *args, status=4))
    assert first["findings"][0]["limit"]["value"] == 1500
    (tmp_path / "local.toml").write_text('["post.tether"]\nversion=1\nmax_tether_mm=1501\nwhy="Local clearance"\n')
    local = json.loads(command(tmp_path, *args, "--profile", "local.toml"))
    assert "post.tether/S/Q" in local["passed"] and local["builds"] == first["builds"]


def test_explain_locates_the_value(tmp_path: Path, tether: Path) -> None:
    result = json.loads(command(tmp_path, "explain", "post.tether/S/Q", PARK, *MAP, "--json"))
    [limit] = result["occurrences"][0]["ends"][0]["cases"][0]["limits"]
    assert limit["value"] == 1500
    source = limit["source"]
    assert tmp_path / source["file"] == tether
    assert "value=1500" in tether.read_text().splitlines()[source["line"] - 1]


def test_find_uses_the_reason(tmp_path: Path, tether: Path) -> None:
    [hit] = json.loads(command(tmp_path, "find", PARK, "--words", "reach", "--json"))["rules"]
    excerpt = hit["excerpt"]
    assert excerpt["field"] == "why" and tmp_path / excerpt["file"] == tether
    assert "reach" in tether.read_text().splitlines()[excerpt["line"] - 1]


def test_report_includes_the_limit(tmp_path: Path, tether: Path) -> None:
    command(tmp_path, "report", PARK, *MAP, "--out", "review.html", status=4)
    [finding] = read_snapshot(tmp_path / "review.html")["run"]["findings"]
    assert finding["severity"] == "error" and finding["limit"]["value"] == 1500


def test_fuzz_exercises_the_exception(tmp_path: Path) -> None:
    file = park(tmp_path, "post_near")
    run(file.parents[1], True, True)
    [rule] = json.loads(
        command(tmp_path, "fuzz", file.relative_to(tmp_path), "--seed", "17", "--cases", "4", "--json")
    )["rules"]
    assert rule["exceptions"] == {"total": 1, "missing": []}


def test_schema_change_sees_the_exception(tmp_path: Path) -> None:
    file = park(tmp_path, "post_near")
    run(file.parents[1], True, True)
    source = (PARK / "schema.toml").read_text()
    (tmp_path / "new.toml").write_text(source.replace('"age_group", ', ""))
    [rule] = json.loads(command(tmp_path, "schema-change", PARK, "new.toml", "--json", status=1))["rules"]
    assert "age_group in limits_by" in rule["reasons"][0]["reason"]
