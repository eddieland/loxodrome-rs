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
    said = json.loads(command(tmp_path, "said", PARK, "frame.posts"))
    assert said["rule"]["limit"]["value"] == 2
    check_refusal(tmp_path, "frame.posts")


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
        why="Up to a metre counts as one level", upper_value=mm(3000), upper_range=(mm(1500), mm(4000)), upper_why="Space to pass underneath"),
    severity="error", exceptions=[When({"staffed": True}, limits={"level_mm": mm(1200), "room_mm": 2800})]""",
    "post_clear": 'AtLeast("min_room_mm", Length, value=1100, why="Walking space around a post"),\n    severity="error"',
}


def inline(file: Path) -> Path:
    file.with_suffix(".toml").unlink()
    if file.stem == "chute_run":
        guide = Path("docs/numbers.md").read_text().split("## Write the code")[1]
        file.write_text(guide.split("```python\n")[1].split("```")[0])
    else:
        start, rest = file.read_text().split("limit=", 1)
        if "When" in LIMITS[file.stem]:
            start = "from loxodrome.rules import When\n" + start
        file.write_text(start + "limit=" + LIMITS[file.stem] + rest.split(")", 1)[1])
    return file


@pytest.mark.parametrize("name", ["post_tether", "chute_run", "chute_band", "frame_posts", "post_near"])
def test_same_declaration(tmp_path: Path, name: str) -> None:
    file = park(tmp_path, name)
    side = file.with_suffix(".toml")
    # The magnitude of the lower endpoint is one more than i64::MAX.
    if name == "frame_posts":
        side.write_text(side.read_text() + "range = [-9223372036854775808, 10]\n")

    if name == "chute_band":
        # The park shares this end through the schema. Compare two literal declarations here.
        side.write_text(
            side.read_text().replace(
                '"headroom_mm"', '{ value = 3000, range = [1500, 4000], why = "Space to pass underneath" }'
            )
        )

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
    file.write_text(code)
    error = command(tmp_path, "check", PARK, status=1)
    code = file.read_text()  # Ruff can move the literal before the rule is loaded.
    line = code[: code.index(new)].count("\n") + 1
    assert f"{file.name}:{line}:" in error


@pytest.mark.parametrize(
    ("name", "edits"),
    [
        ("frame_posts", [("value=2, range=(-1, 10)", "value=2.0, range=(-1.0, 1e1)")]),
        (
            "chute_band",
            [
                ("value=1000", "value=1000.0"),
                ("mm(3000)", "mm(3000.0)"),
                ("mm(1500)", "mm(1.5e3)"),
                ("mm(1200)", "mm(1200.0)"),
                ('"room_mm": 2800', '"room_mm": 2800.0'),
            ],
        ),
    ],
)
def test_whole_decimal_settings(tmp_path: Path, name: str, edits: list[tuple[str, str]]) -> None:
    file = inline(park(tmp_path, name))
    text = file.read_text()
    if name == "frame_posts":
        text = text.replace("value=2", "value=2, range=(-1, 10)")

    def built(source: str) -> object:
        file.write_text(source)
        command(tmp_path, "compile", file.relative_to(tmp_path), "--out", "rule.wasm")
        return json.loads(core.rule_section((tmp_path / "rule.wasm").read_bytes()))["rule"]

    original = built(text)
    for old, new in edits:
        assert text.count(old) == 1
        text = text.replace(old, new)
    assert built(text) == original


@pytest.mark.parametrize("bad", ["2.0000000000000001", "-2.5", "1e-400", "9007199254740992.0", "-9007199254740992.0"])
def test_decorator_checks_the_original_decimal(tmp_path: Path, bad: str) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    with pytest.raises(SchemaError, match="whole number"):
        settings.read(file, file.read_bytes().replace(b"value=2", f"value={bad}".encode()))


def test_fractional_limit_is_a_literal_of_the_wrong_type(tmp_path: Path) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    file.write_text(file.read_text().replace("value=2", "value=2.5"))
    error = command(tmp_path, "check", PARK, status=1)
    assert file.name in error and "2.5" in error and "whole number or a quantity" in error


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("value=2000", "value=0x1"),
        ("value=2000", "value=-(0X1)"),
        ("value=2000", "value=mm(0b10)"),
        ("1500, 2500", "0o10, 2500"),
        ("Length, value=2000", "Length, *[], value=2000"),
        ('"chute.run",', '"chute.run", *[],'),
        ("When(any_of=", "When(*[], any_of="),
        ("value=2000", "value=MAXIMUM"),
        ("value=2000", "value=mm(MAXIMUM)"),
        ("value=2000", "value=mm(2000, 1)"),
        ("value=2000", "value=meters(2)"),
        ("value=2000", "value=2 * 1000"),
        ("value=2000", "value=mm(1000 + 1000)"),
        ("value=2000", 'value=Shared("passage_mm")'),
        ("value=2000", "value=get_limit()"),
        ("value=2000", "value=defaults.maximum"),
        ("value=2000", "value=2000 if True else 0"),
        ("1500, 2500", "1500, MAXIMUM"),
        ('why="Height of the platform"', "why=REASON"),
        ('severity="error"', "severity=LEVEL"),
        ('"min_run_mm"', "NAME"),
        ('"staffed": True', '"staffed": ON'),
        ("exceptions=[", "exceptions=[EXCEPTION, "),
        ('limits={"max_end_mm": 450}', "limits=LIMITS"),
        ('"max_end_mm": 450', "KEY: 450"),
        ('"max_end_mm": 450', '"max_end_mm": int("450")'),
    ],
)
def test_settings_are_literals_at_every_depth(tmp_path: Path, old: str, new: str) -> None:
    file = inline(park(tmp_path, "chute_run"))
    source = "MAXIMUM = 2000\n" + file.read_text().replace(old, new, 1)
    line = source[: source.index(new)].count("\n") + 1
    with pytest.raises(SchemaError) as error:
        settings.read(file, source.encode())
    assert (
        str(error.value)
        == f"{file}:{line}: write the literal value here or use a shared number in {file.with_suffix('.toml')}"
    )


@pytest.mark.parametrize(
    ("binding", "name"),
    [
        ("from loxodrome.rules import meters as mm", "mm"),
        ("from other import mm", "mm"),
        ("from loxodrome.rules import AtLeast as Input", "Input"),
        ("import helper as rule", "rule"),
    ],
)
def test_inline_names_have_one_import(tmp_path: Path, binding: str, name: str) -> None:
    file = inline(park(tmp_path, "chute_run"))
    code = file.read_text().replace("value=2000", "value=mm(2000)").replace("@rule(", binding + "\n@rule(")
    with pytest.raises(SchemaError, match=rf"chute_run.py:\d+: .*from loxodrome.rules import {name}\b"):
        settings.read(file, code.encode())


@pytest.mark.parametrize(
    ("imports", "spelling"),
    [
        ("from loxodrome.rules import meters as mm", "mm(1500)"),
        ("import loxodrome.rules as r", "r.mm(1500)"),
        ("from loxodrome.rules import mm as distance", "distance(1500)"),
        ("", "mm(1500)"),
    ],
)
def test_inline_unit_needs_a_direct_import(tmp_path: Path, imports: str, spelling: str) -> None:
    file = inline(park(tmp_path, "post_tether"))
    code = file.read_text().replace(", mm, ", ", ").replace("value=1500", f"value={spelling}")
    file.write_text(imports + "\n" + code)
    assert "from loxodrome.rules import mm" in command(tmp_path, "check", PARK, status=1)


def test_rule_import_is_also_direct(tmp_path: Path) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    code = file.read_text().replace(", rule\n", ", rule as check\n").replace("@rule(", "@check(")
    with pytest.raises(SchemaError, match="from loxodrome.rules import rule"):
        settings.read(file, code.encode())


def test_no_star_import_but_unrelated_local_names_are_allowed(tmp_path: Path) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    code = file.read_text()
    with pytest.raises(SchemaError, match="from loxodrome.rules import AtMost"):
        settings.read(file, code.replace("AtMost, Example, Measured, draw, fails, no_verdict, rule", "*").encode())
    local = """def helper(AtMost):
    global other
    rule = AtMost
    other.AtMost = globals()["AtMost"]
    other["AtMost"] = rule
class C:
    AtMost = 1
"""
    assert settings.read(file, (local + code).encode()).text == settings.read(file).text


def test_count_is_not_a_length_even_with_a_unit_in_its_name(tmp_path: Path) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    source = "from loxodrome.rules import mm\n" + file.read_text()
    source = source.replace("max_posts", "max_posts_mm").replace("value=2", "value=mm(2)")
    with pytest.raises(SchemaError, match="literal value here"):
        settings.read(file, source.encode())


@pytest.mark.parametrize(
    ("change", "field", "before", "after"),
    [
        ("def change():\n    global mm\n    mm = meters\nchange()", "value=mm(", "2000000 um", "2000000000 um"),
        ("class C:\n    global AtMost\n    AtMost = Input", "limit=AtMost", "'AtMost'", "'Input'"),
        ("for AtMost in [Below]: pass", "limit=AtMost", "'AtMost'", "'Below'"),
        ("class AtMost(Below): pass", "limit=AtMost", "'AtMost'", "chute_run.AtMost"),
        ("def mm(n): return n", "value=mm(", "2000000 um", "2000"),
        ("globals()['mm'] = lambda n: meters(n) if n == 2500 else original(n)", "2500", "2500000 um", "2500000000 um"),
        ("globals().update(When=lambda **kw: condition(**kw, off=True))", "exceptions=", "<absent>", "True"),
        ("def When(**kw):\n    kw['any_of'][0]['staffed'] = 1\n    return condition(**kw)", "staffed", "True", "1"),
        ("def When(**kw):\n    kw['limits']['max_end_mm'] = 451\n    return condition(**kw)", "450", "450", "451"),
        (
            "def When(**kw):\n    kw['limits'].setdefault('max_start_mm', 1900)\n    return condition(**kw)",
            "limits=",
            "<absent>",
            "1900",
        ),
        (
            "def rule(*a, **k):\n    k['severity'] = 'info'\n    return declare(*a, **k)",
            "severity=",
            "'error'",
            "'info'",
        ),
        (
            "def Input(*a, **k):\n    k['why'] = 'new'\n    return extra(*a, **k)",
            "Exclude",
            "'Exclude short steps'",
            "'new'",
        ),
    ],
)
def test_received_settings_at_the_literal(tmp_path: Path, change: str, field: str, before: str, after: str) -> None:
    file = inline(park(tmp_path, "chute_run"))
    source = file.read_text().replace("value=2000", "value=mm(2000)").replace("1500, 2500", "1500,\n        mm(2500)")
    source = source.replace("], limits=", "],\n        limits=")
    setup = "from loxodrome.rules import Below, meters\noriginal, condition, declare, extra = mm, When, rule, Input\n"
    source = source.replace("@rule(", f"{setup}{change}\n@rule(")
    file.write_text(source)
    error = command(tmp_path, "check", PARK, status=1)
    source = file.read_text()
    line = source[: source.index(field, source.index("@rule("))].count("\n") + 1
    assert f"{file.name}:{line}:" in error and before in error and after in error and "received" in error, error


@pytest.mark.parametrize("restore", [False, True])
def test_freeze_conditions_at_decoration(tmp_path: Path, restore: bool) -> None:
    file = inline(park(tmp_path, "post_near"))
    saved, later = (1900, 200) if restore else (200, 1900)
    helper = f"""original = When
def When(where, *, limits):
    global captured
    captured = limits
    captured["max_gap_mm"] = {saved}
    return original(where, limits=limits)

"""
    source = file.read_text().replace("@rule(", helper + "@rule(")
    file.write_text(source + f'\ncaptured["max_gap_mm"] = {later}\n')
    if restore:
        result = command(tmp_path, "check", PARK, status=1)
        assert "200 in the source" in result and "received 1900" in result
    else:
        said = json.loads(command(tmp_path, "said", PARK, "post.near"))
        assert said["rule"]["exceptions"][0]["limit"]["count"] == 200
        check_refusal(tmp_path, "post.near")


def check_refusal(tmp_path: Path, name: str) -> None:
    # These Python declarations work, but the fixtures fail strict typing or Ruff.
    checked = command(tmp_path, "check", PARK, status=1)
    judged = command(tmp_path, "judge", PARK, "--map", (PARK / "results.json").resolve(), "--json", status=1)
    [stop] = json.loads(judged)["stopped"]
    assert stop["rule"] == name and f"FAILS {name}:" in checked and stop["why"] in checked


def test_compare_before_compile_and_cache_reuse(tmp_path: Path) -> None:
    file = inline(park(tmp_path, "post_tether"))
    shutil.copy(PARK / "tethers.json", tmp_path / MAP[1])
    source = file.read_text().replace("value=1500, range=(1000, 2000)", "value=mm(2)")
    file.write_text(source)
    assert "1 built" in command(tmp_path, "compile", PARK)
    assert "1 reused" in command(tmp_path, "compile", PARK)
    out = tmp_path / "target/try" / PARK
    old = {p: p.read_bytes() for p in out.glob("post_tether.*")}
    file.write_text(
        source.replace(
            "@rule(",
            "from loxodrome.rules import meters\n\nscope: dict[str, object] = globals()\nscope.update(mm=meters)\n\n@rule(",
        )
    )
    for args in (
        ("check", PARK),
        ("compile", PARK),
        ("compile", file.relative_to(tmp_path)),
        ("judge", PARK, *MAP, "--json"),
    ):
        run = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", *args], cwd=tmp_path, capture_output=True, text=True
        )
        error = run.stdout + run.stderr
        line = next(i for i, s in enumerate(file.read_text().splitlines(), 1) if "value=mm(2)" in s)
        assert run.returncode and f"{file.name}:{line}:" in error and "2000 um" in error and "2000000 um" in error, (
            error
        )
        if args[0] == "judge":
            assert not json.loads(run.stdout)["builds"]
    assert old and all(p.read_bytes() == contents for p, contents in old.items())


def test_named_default_is_refused_even_with_a_warm_cache(tmp_path: Path) -> None:
    from tests.test_watch import MAP

    file = inline(park(tmp_path, "frame_posts"))
    shutil.copy(MAP, tmp_path / MAP)
    assert "1 built" in command(tmp_path, "compile", PARK)
    assert "1 reused" in command(tmp_path, "compile", PARK)
    source = file.read_text().replace("@rule(", "MAXIMUM = 2\n\n\n@rule(").replace("value=2", "value=MAXIMUM")
    file.write_text(source)
    assert "literal value here" in command(tmp_path, "check", PARK, status=1)
    report = json.loads(command(tmp_path, "judge", PARK, "--map", MAP, "--json", status=1))
    assert "frame.posts" not in report["builds"] and "literal value here" in report["stopped"][0]["why"]


def test_watch_compares_again_after_an_import_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.rules.watch import _Watch

    file = inline(park(tmp_path, "post_tether"))
    source = file.read_text().replace("value=1500", "value=mm(1500)")
    file.write_text(source.replace("@rule(", "from tests.park.helper import READY  # noqa: F401\n\n@rule("))
    (tmp_path / PARK / "helper.py").write_text("from bridge import READY\n")
    (tmp_path / "bridge.py").write_text("try:\n    import outside\nexcept ImportError:\n    pass\nREADY = True\n")
    outside = tmp_path / "outside.py"
    outside.write_text("raise ImportError('under repair')\n")
    monkeypatch.chdir(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    watch = _Watch(work, file.relative_to(tmp_path), Path(MAP[1]), None)
    # Watch now compiles the external helper too. Put the optional import
    # in a package initializer, which Python executes before its child.
    with pytest.raises(SchemaError, match="bridge.py.*leave errors alone"):
        watch.prepare(watch.inputs())
    Path("bridge").mkdir()
    Path("bridge.py").rename("bridge/__init__.py")
    Path("bridge/value.py").write_text("READY = True\n")
    (PARK / "helper.py").write_text("from bridge.value import READY\n")
    watch.prepare(watch.inputs())
    previous = watch.inputs()
    outside.write_text(
        "from sys import modules\nfrom loxodrome.rules import meters\n"
        "modules['tests.park.rules.post_tether'].mm = meters\n"
    )
    assert previous != watch.inputs()
    with pytest.raises(SchemaError, match="1500000 um .*received 1500000000 um"):
        watch.prepare(watch.inputs())
    outside.write_text("raise ImportError('unavailable')\n")
    watch.prepare(watch.inputs())
    outside.write_text("READY = True\n")
    assert watch.inputs()["sources"] != watch.sources
    watch.prepare(watch.inputs())


def test_watch_rebuilds_a_rule_named_kinds(tmp_path: Path) -> None:
    from tests.test_watch import MAP, comparable, full, watching

    file = inline(park(tmp_path, "frame_posts"))
    file = file.rename(file.with_name("kinds.py"))
    shutil.copy(MAP, tmp_path / MAP)
    source = (
        file.read_text()
        .replace("@rule(", "MAXIMUM = 2\n\n\n@rule(")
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
        file.write_text(source.replace("value=2", "value=MAXIMUM"))
        error = answer()["build"]["error"]
        assert "kinds.py:" in error and "literal value here" in error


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
        assert first["calls"] > 0 and changed["calls"] > 0
        assert comparable(changed["judge"]) == comparable(full(tmp_path))
        builds = [step["judge"]["builds"]["post.clear"] for step in (first, changed)]
        assert builds[0]["module"] != builds[1]["module"] and builds[0]["source"] != builds[1]["source"]
        file.write_text(initial.replace("    mm,", "    meters as mm,").replace("value=1100", "value=mm(2)"))
        assert "from loxodrome.rules import mm" in answer()["build"]["error"]
        # A decimal edit alone can change which value the helper hands to @rule.
        (tmp_path / "units").mkdir()
        (tmp_path / "units/value.py").write_text("READY = True\n")
        (tmp_path / "units/__init__.py").write_text(
            "from sys import modules\nfrom loxodrome.rules import mm, meters\n"
            "modules['tests.park.rules.post_clear'].mm = lambda n: meters(n) if n == 2 else mm(n)\nREADY = True\n"
        )
        conditional = initial.replace("@rule(", "from units.value import READY\n@rule(")
        conditional = conditional.replace("value=1100", "value=mm(1100)")
        file.write_text(conditional)
        assert "judge" in answer()
        file.write_text(conditional.replace("mm(1100)", "mm(2)"))
        assert "received 2000000 um" in answer()["build"]["error"]
        file.write_text(initial.replace("1100", "0x1"))
        assert "literal value here" in answer()["build"]["error"]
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


@pytest.mark.parametrize(
    ("old", "new", "repair"),
    [
        ("value=2", "value=DEFAULT+1", "literal value here"),
        ("value=2", "value=2, *[]", "literal value here"),
        ("AtMost, Example, Measured, draw, fails, no_verdict, rule", "*", "from loxodrome.rules import AtMost"),
    ],
)
def test_same_repair_before_import_and_on_compile(tmp_path: Path, old: str, new: str, repair: str) -> None:
    file = inline(park(tmp_path, "frame_posts"))
    file.write_text(file.read_text().replace(old, new))
    assert repair in command(tmp_path, "check", PARK, status=1)
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "compile", file.relative_to(tmp_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode and repair in result.stderr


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
