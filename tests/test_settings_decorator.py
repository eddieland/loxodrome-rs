"""The source location changes. The declaration and example answers must stay put."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import core, settings
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.report import read_snapshot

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


@pytest.mark.parametrize("name", ["Posts", "AtMost"])
def test_subclass_with_its_own_value(tmp_path: Path, name: str) -> None:
    file = park(tmp_path, "frame_posts")
    custom = f"""class {name}(AtMost):
    def __init__(self, *, value: str) -> None:
        super().__init__(value)
        self.inline = True


"""
    file.write_text(
        file.read_text().replace("@rule", custom + "@rule").replace("limit=AtMost(", f"limit={name}(value=")
    )
    assert "ok    frame.posts" in command(tmp_path, "check", PARK)


# Compare hand-written settings with the published park files.
LIMITS = {
    "frame_posts": 'AtMost("max_posts", value=2, why="The installation sheet has room for two entries."), severity="warning"',
    "post_tether": (
        'AtMost("max_tether_mm", Length, exact=True, value=1500, range=(1000, 2000), '
        'why="The tether must reach the post"), severity="error"'
    ),
    "post_near": """AtMost("max_gap_mm", Length, value=500, range=(100, 2000), why="Nobody walks into it"),
    severity="error", exceptions=[When({"age_group": "toddlers"}, limits={"max_gap_mm": 200})]""",
    "chute_band": """Band("level_mm", "room_mm", Length, value=1000, range=(500, 2500),
        why="Up to a metre counts as one level", upper_value=Shared("headroom_mm")),
    severity="error", exceptions=[When({"staffed": True}, limits={"level_mm": 1200, "room_mm": 2800})]""",
    "post_clear": 'AtLeast("min_room_mm", Length, value=1100, why="Walking space around a post"),\n    severity="error"',
}


def inline(file: Path) -> Path:
    file.with_suffix(".toml").unlink()
    if file.stem == "chute_run":
        guide = Path("docs/numbers.md").read_text().split("## Write the code")[1]
        file.write_text(guide.split("```python\n")[1].split("```")[0])
    else:
        start, rest = file.read_text().split("limit=", 1)
        imports = [name for name in ("When", "Shared") if name in LIMITS[file.stem]]
        if imports:
            start = "from loxodrome.rules import " + ", ".join(imports) + "\n" + start
        file.write_text(start + "limit=" + LIMITS[file.stem] + rest.split(")", 1)[1])
    return file


@pytest.mark.parametrize("name", ["post_tether", "chute_run", "chute_band", "frame_posts", "post_near"])
def test_same_declaration(tmp_path: Path, name: str) -> None:
    file = park(tmp_path, name)
    side = file.with_suffix(".toml")
    # The magnitude of the lower endpoint is one more than i64::MAX.
    if name == "frame_posts":
        side.write_text(side.read_text() + "range = [-9223372036854775808, 10]\n")

    def declaration() -> object:
        command(tmp_path, "compile", file.relative_to(tmp_path), "--out", "rule.wasm")
        return json.loads(core.rule_section((tmp_path / "rule.wasm").read_bytes()))["rule"]

    original = declaration()
    inline(file)
    if name == "frame_posts":
        file.write_text(file.read_text().replace("value=2", "value=2, range=(-(9223372036854775808), 10)"))
    assert declaration() == original
    # Even an empty side file competes. Both paths must survive the CLI.
    side.touch()
    error = command(tmp_path, "check", PARK, status=1)
    assert file.name in error and side.name in error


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
    file = inline(park(tmp_path, "chute_run"))
    code = file.read_text().replace(old, new, 1)
    line = code[: code.index(new)].count("\n") + 1
    file.write_text(code)
    assert f"{file.name}:{line}:" in command(tmp_path, "check", PARK, status=1)


def test_fractional_limit_is_a_literal_of_the_wrong_type(tmp_path: Path) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    file.write_text(file.read_text().replace("value=2", "value=2.5"))
    error = command(tmp_path, "check", PARK, status=1)
    assert file.name in error and "2.5" in error and "whole number or a quantity" in error


def test_literal_and_constant(tmp_path: Path) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    raw = file.read_text()
    declared = settings.read(file)
    with pytest.raises(SchemaError, match="compare"):
        declared.fill("", "")
    constant = "COUNT = 2\n" + raw.replace("value=2", "value=COUNT")
    file.write_text(constant)
    assert settings.read(file).text == declared.text
    assert settings.read(file).code != settings.read(file, constant.replace("COUNT = 2", "COUNT = 3").encode()).code
    assert declared.code == settings.read(file, raw.replace("value=2", "value=30").encode()).code


@pytest.mark.parametrize(
    "assignment",
    [
        "from helpers import COUNT",
        "COUNT = 2\nfrom helpers import COUNT",
        "COUNT = 2\nimport helpers as COUNT",
        "COUNT = 2\nfrom helpers import *",
        "COUNT = 2\nCOUNT = 3",
        "COUNT = OTHER = 2",
        "OTHER = 2\nCOUNT = OTHER",
        "COUNT = int(2)",
        "if True:\n    COUNT = 2",
    ],
)
def test_only_one_direct_binding(tmp_path: Path, assignment: str) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    code = assignment + "\n" + file.read_text().replace("value=2", "value=COUNT")
    line = code[: code.index("value=COUNT")].count("\n") + 1
    with pytest.raises(SchemaError, match=rf"{file.name}:{line}: .*literal"):
        settings.read(file, code.encode())


@pytest.mark.parametrize(
    "touch", ['LIMITS.setdefault("max_gap_mm", 1900)', 'LIMITS["max_gap_mm"] = 1900', "other = LIMITS"]
)
def test_no_mutable_defaults(tmp_path: Path, touch: str) -> None:
    file = inline(park(tmp_path, "post_near"))
    code = file.read_text().replace('limits={"max_gap_mm": 200}', "limits=LIMITS")
    code = "LIMITS = {}\n" + touch + "\n" + code
    line = code[: code.index("limits=LIMITS")].count("\n") + 1
    with pytest.raises(SchemaError, match=rf"{file.name}:{line}: .*literal"):
        settings.read(file, code.encode())


def helper_rule(tmp_path: Path) -> tuple[Path, Path]:
    file = inline(park(tmp_path, "frame_posts"))
    body = file.read_text().replace("value=2", "value=MAXIMUM")
    file.write_text(
        body.replace("@rule(", "MAXIMUM = 2\nfrom tests.park.helper import READY  # noqa: E402, F401\n\n\n@rule(")
    )
    helper = file.parents[1] / "helper.py"
    helper.write_text("READY = True\n")
    return file, helper


def test_imported_change_cannot_use_a_cached_module(tmp_path: Path) -> None:
    from tests.test_watch import MAP

    file, helper = helper_rule(tmp_path)
    shutil.copy(MAP, tmp_path / MAP)
    assert "1 built" in command(tmp_path, "compile", PARK)
    assert "1 reused" in command(tmp_path, "compile", PARK)
    helper.write_text(
        "from sys import modules\nsetattr(modules['tests.park.rules.frame_posts'], 'MAXIMUM', 1)\nREADY = True\n"
    )
    line = next(i for i, s in enumerate(file.read_text().splitlines(), 1) if "value=MAXIMUM" in s)
    for args in [
        ("check", PARK),
        ("compile", PARK),
        ("compile", file.relative_to(tmp_path)),
        ("judge", PARK, "--map", MAP, "--json"),
    ]:
        result = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", *args], cwd=tmp_path, text=True, capture_output=True
        )
        out = result.stdout + result.stderr
        assert (
            result.returncode and f"{file.name}:{line}:" in out and "2 in the source" in out and "received 1" in out
        ), out
        if args[0] == "judge":
            assert "frame.posts" not in json.loads(result.stdout)["builds"]


def test_snapshot_at_decoration_survives_a_later_restore(tmp_path: Path) -> None:
    file = inline(park(tmp_path, "post_near"))
    code = file.read_text().replace('limits={"max_gap_mm": 200}', "limits=LIMITS")
    code = code.replace("@rule(", "LIMITS = {}\nfrom tests.park.helper import restore\n\n@rule(")
    file.write_text(code + "\nrestore()\n")
    (file.parents[1] / "helper.py").write_text(
        "from sys import modules\nlimits = modules['tests.park.rules.post_near'].LIMITS\n"
        "limits.setdefault('max_gap_mm', 1900)\ndef restore():\n    limits.clear()\n"
    )
    error = command(tmp_path, "check", PARK, status=1)
    assert file.name in error and "exceptions[0]" in error and "{}" in error and "1900" in error, error


def test_watch_rebuilds_a_rule_named_kinds(tmp_path: Path) -> None:
    from tests.test_watch import MAP, comparable, full, watching

    file = inline(park(tmp_path, "frame_posts"))
    file = file.rename(file.with_name("kinds.py"))
    shutil.copy(MAP, tmp_path / MAP)
    source = (
        file.read_text()
        .replace("@rule(", "MAXIMUM = 2\n\n\n@rule(")
        .replace("value=2", "value=MAXIMUM")
        .replace(
            "return Measured(frame.written(Frame.posts))",
            "count = frame.written(Frame.posts)\n    if count == 1:\n        return Measured(2 * MAXIMUM - 2)\n    return Measured(count)",
        )
        .replace('["P", "Q", "P"]', '["P", "Q", "P", "P"]')
        .replace('fails("S", 3', 'fails("S", 4')
    )
    file.write_text(source)
    full(tmp_path)  # Format before comparing source digests.
    source = file.read_text()
    with watching(tmp_path, file.relative_to(tmp_path)) as answer:
        first = answer()
        assert not any(f["rule"] == "frame.posts" for f in first["judge"]["findings"]), first
        file.write_text(source.replace("MAXIMUM = 2", "MAXIMUM = 3"))
        changed = answer()
        fresh = full(tmp_path)
        assert any(f["rule"] == "frame.posts" for f in fresh["findings"]), fresh
        assert comparable(changed["judge"]) == comparable(fresh)
        assert changed["calls"] > 0
        file.write_text(source.replace("MAXIMUM = 2", "MAXIMUM = 2\nfrom helpers import MAXIMUM"))
        error = answer()["build"]["error"]
        assert "kinds.py:" in error and "literal" in error


def test_watch_compares_on_helper_and_literal_edits(tmp_path: Path) -> None:
    from tests.test_watch import MAP, watching

    file, helper = helper_rule(tmp_path)
    shutil.copy(MAP, tmp_path / MAP)
    with watching(tmp_path, file.relative_to(tmp_path)) as answer:
        assert "judge" in answer()
        helper.write_text(
            "from sys import modules\nsetattr(modules['tests.park.rules.frame_posts'], 'MAXIMUM', 1)\nREADY = True\n"
        )
        error = answer()["build"]["error"]
        assert "2 in the source" in error and "received 1" in error
        helper.write_text("READY = True\n")
        assert "judge" in answer()
        direct = file.read_text().replace("value=MAXIMUM", "value=1")
        file.write_text(direct)
        assert "judge" in answer()
        file.write_text(direct.replace("value=1", "value=0x1"))
        assert "error" in answer()["build"]
        assert "error" in command(
            tmp_path, "watch", file.relative_to(tmp_path), PARK, "--map", MAP, "--json", "--once", status=2
        )


def test_watch_follows_an_external_import_even_after_a_refusal(tmp_path: Path) -> None:
    from tests.test_watch import MAP, watching

    file, helper = helper_rule(tmp_path)
    shutil.copy(MAP, tmp_path / MAP)
    helper.write_text("from outside import READY\n")
    outside = tmp_path / "outside.py"
    outside.write_text(
        "from sys import modules\nsetattr(modules['tests.park.rules.frame_posts'], 'MAXIMUM', 1)\nREADY = True\n"
    )
    with watching(tmp_path, file.relative_to(tmp_path)) as answer:
        assert "received 1" in answer()["build"]["error"]
        outside.write_text("READY =\n")
        assert "SyntaxError" in answer()["build"]["error"]
        outside.write_text("READY = True\n")
        assert "judge" in answer()
        outside.write_text(
            "from sys import modules\n"
            "from pathlib import Path\n"
            "owner = modules['tests.park.rules.frame_posts']\n"
            "if 'value=3' in Path(owner.__file__).read_text():\n"
            "    owner.LEVEL = 'info'\n"
            "READY = True\n"
        )
        source = file.read_text().replace("MAXIMUM = 2", "LEVEL = 'warning'")
        source = source.replace('severity="warning"', "severity=LEVEL").replace("value=MAXIMUM", "value=2")
        file.write_text(source)
        assert "judge" in answer()
        file.write_text(source.replace("value=2", "value=3"))
        assert "received 'info'" in answer()["build"]["error"]


def test_watch_changes_just_the_settings(tmp_path: Path) -> None:
    from tests.test_watch import MAP, RULE, SETTINGS, comparable, full, watching

    file = park(tmp_path, "post_clear")
    shutil.copy(MAP, tmp_path / MAP)
    inline(file)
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
        (tmp_path / SETTINGS).symlink_to("missing.toml")
        error = answer()["build"]["error"]
        assert str(RULE) in error and str(SETTINGS) in error
        (tmp_path / SETTINGS).unlink()
        assert not answer()["diff"]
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
    inline(file)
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
    file = inline(park(tmp_path, "frame_posts"))
    file.write_text("from missing import DEFAULT\n" + file.read_text().replace("value=2", "value=DEFAULT+1"))
    assert "use a literal here" in command(tmp_path, "check", PARK, status=1)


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
    inline(file)
    return file


MAP = ("--map", PARK / "tethers.json")


def test_numbers_guide(tmp_path: Path) -> None:
    inline(park(tmp_path, "chute_run"))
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
    file = inline(park(tmp_path, "post_near"))
    [rule] = json.loads(
        command(tmp_path, "fuzz", file.relative_to(tmp_path), "--seed", "17", "--cases", "4", "--json")
    )["rules"]
    assert rule["exceptions"] == {"total": 1, "missing": []}


def test_schema_change_sees_the_exception(tmp_path: Path) -> None:
    inline(park(tmp_path, "post_near"))
    source = (PARK / "schema.toml").read_text()
    (tmp_path / "new.toml").write_text(source.replace('"age_group", ', ""))
    [rule] = json.loads(command(tmp_path, "schema-change", PARK, "new.toml", "--json", status=1))["rules"]
    assert "age_group in limits_by" in rule["reasons"][0]["reason"]
