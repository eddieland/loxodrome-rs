"""The guide is a transcript of ten independent edits to the park and playground."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.fuzz.builds import _module
from loxodrome.rules.load import printed

LOX = Path(".venv/bin/lox").resolve()
PARK = Path("tests/park")
PLAY = Path("example/playground")
GUIDE = Path("docs/schema-change.md")
SPLIT = """
[kind.ShortSlide]
is = "Slide"
about = "A first slide for toddlers."

[kind.LongSlide]
is = "Slide"
about = "A slide for older children."
"""
CHUTE = '[kind.Chute.geometry]\nholds = "line_maybe_z"\nrequired = true\n'
CASES = [
    ("Add optional paint", "swing_room", "", '\n[kind.Swing.paint]\nholds = "text"\nabout = "The colour."\n', 0),
    ("Rename seats", "swing_room", "Swing.seats", "Swing.seat_count", 1),
    ("Add a choice", "swing_room", '"toddlers", "all"', '"toddlers", "all", "teens"', 0),
    ("Remove a choice", "swing_room", '"toddlers", "all"', '"all"', 1),
    ("Survey the beam", "swing_room", 'holds = "line"', 'holds = "line_maybe_z"\nunit = "mm"\ndatum = "bench"', 1),
    ("Record heights in micrometers", "chute_ends", CHUTE + 'unit = "mm"', CHUTE + 'unit = "um"', 0),
    ("Split Slide in two", "post_clear", "", SPLIT, 1),
    ("Link to several pits", "chute_ends", 'link = "Pit"', 'links = "Pit"', 1),
    ("Require the seat count", "swing_room", 'holds = "whole number"', 'holds = "whole number"\nrequired = true', 1),
    ("Edit an about", "swing_room", "How many seats hang from the beam.", "How many seats are usable.", 0),
]


def command(old: Path, new: Path, *flags: str, status: int = 0) -> str:
    result = subprocess.run([LOX, "schema-change", old, new, *flags], capture_output=True, text=True)
    assert result.returncode == status, result.stdout + result.stderr
    if status == 2:
        assert not result.stdout and "Traceback" not in result.stderr
        return result.stderr
    return result.stdout


def park(tmp: Path, *names: str) -> Path:
    old = tmp / "old"
    (old / "rules").mkdir(parents=True)
    shutil.copyfile(PARK / "schema.toml", old / "schema.toml")
    for name in names:
        (old / "rules" / f"{name}.wasm").write_bytes(_module(PARK / "rules" / f"{name}.py"))
    return old


def transcript(tmp: Path) -> str:
    shown = []
    footer = ""
    for i, (title, name, before, after, status) in enumerate(CASES):
        old = PLAY if name == "swing_room" else park(tmp / str(i), name)
        source = (old / "schema.toml").read_text()
        assert not before or source.count(before) == 1
        proposed = tmp / "proposal.toml"
        proposed.write_text(source.replace(before, after) if before else source + after)
        output = command(old, proposed, status=status)
        assert output.count("Cannot see") == 1
        body, footer = output.rsplit("\n", 2)[:2]
        shown.append(f"{i + 1}. {title}\n{body}")
    return "\n\n".join([*shown, footer])


def test_guide(tmp_path: Path) -> None:
    assert transcript(tmp_path) == GUIDE.read_text().split("```text\n")[1].split("\n```")[0]


def test_standalone_source(tmp_path: Path) -> None:
    old = tmp_path / "park-before"
    (old / "rules").mkdir(parents=True)
    for name in ("words.py", "schema.toml", "rules/swing_room.toml", "rules/swing_room.py"):
        (old / name).write_text((PLAY / name).read_text().replace("from example.playground.", "from "))
    before = {p: p.read_bytes() for p in old.rglob("*") if p.is_file()}
    assert "FITS  swing.room" in command(old, old)
    assert before == {p: p.read_bytes() for p in old.rglob("*") if p.is_file()}
    (old / "rules/swing_room.py").write_text("bad syntax !")
    assert "swing_room.py" in command(old, old, status=2)


def compare(old: Path, text: str, status: int = 0) -> dict[str, Any]:
    new = old.parent / "new"
    new.mkdir(exist_ok=True)
    (new / "schema.toml").write_text(text)
    report = json.loads(command(old, new, "--json", status=status))
    return {r["id"]: r for r in report["rules"]}


def test_scope_and_settings(tmp_path: Path) -> None:
    old = park(tmp_path, "net_tested", "post_near", "post_load", "chute_run", "post_room")
    schema = (old / "schema.toml").read_text()
    for change in (
        schema.replace('"toddlers", "all"', '"all", "toddlers"'),
        schema.replace("No rule reads it.", "Still unused.").replace("version = 2", "version = 3"),
        schema + '\n[kind.Lamp]\nabout = "A light."\n',
        schema.replace(
            "[kind.Frame.geometry]", '[kind.Frame.paint]\nholds = "text"\nabout = "Finish."\n[kind.Frame.geometry]'
        ),
    ):
        assert {r["status"] for r in compare(old, change).values()} == {"FITS"}
    for before, after, affected in [
        ("Who may lean on it.", "Who leaned on it.", {"post.near"}),
        ("Who it is made for.", "Who rode it.", {"net.tested", "post.near", "post.load"}),
        ("The corner that it lies in.", "The corner that owns it.", {"net.tested"}),
        ("What carries it.", "What originally carried it.", {"post.near", "post.load", "post.room"}),
        ("An attendant helps riders down.", "An attendant is assigned.", {"chute.run"}),
        ('"staffed", "has_rail"', '"has_rail", "staffed"', {"chute.run"}),
        ('datum = "park-bench-1"', 'datum = "park-bench-1"\nheight_severity = "warning"', {"chute.run"}),
        ("kg = 1000", "kg = 1100", {"net.tested"}),
        ("value = 1500", "value = 1400", {"post.room"}),
        ("", '\n[kind.Seesaw]\nis = "Frame"\nabout = "A balance beam."\n', {"post.room", "post.load", "post.near"}),
    ]:
        now = schema.replace(before, after) if before else schema + after
        rules = compare(old, now)
        assert {name for name, r in rules.items() if r["status"] != "FITS"} == affected, before
        assert all(rules[name]["status"] == "LOOK AT IT" for name in affected)
    missing = schema.replace('"staffed", ', "")
    assert compare(old, missing, 1)["chute.run"]["status"] == "BUILD AGAIN CANNOT HELP"
    extra = schema.replace('"is_wet"]', '"is_wet", "fenced"]')
    extra += '\n[kind.Net.fenced]\nholds = "yes or no"\nabout = "Behind a fence."\n'
    rules = compare(old, extra)
    assert {name for name, r in rules.items() if r["status"] != "FITS"} == {"net.tested", "post.near"}
    assert rules["net.tested"]["reasons"][0]["line"] == 6


def test_schemas_and_setup(tmp_path: Path) -> None:
    old, new = tmp_path / "old.toml", tmp_path / "new.toml"
    source = (PLAY / "schema.toml").read_text()
    old.write_text(source)
    assert "new.toml" in command(old, new, status=2)
    new.write_text("not toml")
    assert "new.toml:1" in command(old, new, "--json", status=2)
    new.write_text(source.replace("required = true", "required = false"))
    data = json.loads(command(old, new, "--json"))
    assert data["rules"] == [] and data["data"][0]["action"] == "may_omit"
    new.write_text(source.replace("Swing.seats", "Swing.seat_count"))
    assert "refused" in command(old, new, status=1)
    assert sorted(tmp_path.iterdir()) == [new, old]


def test_data_without_building_the_proposal(tmp_path: Path) -> None:
    old = PARK / "schema.toml"
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/broken.wasm").write_bytes(b"not a module")
    source = old.read_text().replace("kg = 1000", "kg = 1200").replace('links = "Post"', 'link = "Post"')
    (tmp_path / "schema.toml").write_text(source.replace("at_least = 1\n", ""))
    report = json.loads(command(old, tmp_path, "--json", status=1))
    assert not report["rules"]
    changes = [d["reason"] for d in report["data"]]
    assert changes == [
        "Rows with several ids in net.posts are refused. Give one.",
        "Check net.tested_with in kg. Each kg now counts 1200 instead of 1000.",
        "Rows with several ids in slide.posts are refused. Give one.",
    ]


def test_unit_only_in_code(tmp_path: Path) -> None:
    old = park(tmp_path)
    schema = (old / "schema.toml").read_text().replace("kg = 1000", "kg = 1000, lb = 454")
    (old / "schema.toml").write_text(schema)
    source = (PARK / "rules/net_tested.py").read_text()
    code = 'if net.tested_with < Weight(1, "lb"):\n        return Measured.nothing()\n    return Measured'
    (old / "rules/net_tested.py").write_text(source.replace("return Measured", code))
    shutil.copyfile(PARK / "rules/net_tested.toml", old / "rules/net_tested.toml")
    rules = compare(old, schema.replace("lb = 454", "lb = 453.6"))
    assert rules["net.tested"]["status"] == "LOOK AT IT"
    assert "Weight.lb" in rules["net.tested"]["reasons"][0]["reason"]
    rules = compare(old, schema.replace(", lb = 454", ""), 1)
    assert rules["net.tested"]["status"] == "BUILD AGAIN CANNOT HELP"


def test_tell_both_sides_to_update_an_optional_measurement(tmp_path: Path) -> None:
    old = park(tmp_path, "chute_drops")
    (old / "measures").mkdir()
    name = "measures/park-measures.wasm"
    shutil.copyfile(PARK / name, old / name)
    schema = (old / "schema.toml").read_text()
    before = 'gives = "Length"\nmay_be_none = true'
    report = compare(old, schema.replace(before, 'gives = "Length"'), 1)["chute.drops"]
    assert report["status"] == "BUILD AGAIN CANNOT HELP"
    assert (
        report["reasons"][0]["reason"]
        == "sand must now return a value. Update the measurement implementation and its callers."
    )


def test_stale_module_and_strict_loader(tmp_path: Path) -> None:
    old = park(tmp_path, "net_tested")
    # An old build takes precedence over a source with its id beside it, and nobody imports that.
    source = "from loxodrome.rules import rule\n\nraise AssertionError\n\n\n@rule('net.tested')\ndef never(): ...\n"
    (old / "rules/net_tested.py").write_text(source)
    shutil.copyfile(PARK / "rules/net_tested.toml", old / "rules/net_tested.toml")
    schema = old / "schema.toml"
    edit = schema.read_text() + '\n[kind.Lamp]\nabout = "A light."\n'
    assert compare(old, edit)["net.tested"]["status"] == "FITS"
    # Another id that can be read is another rule, and the change may break it.
    source = old / "rules/net_tested.py"
    good = source.read_text()
    source.write_text(good.replace("net.tested", "net.other"))
    assert "net_tested.py (net.other)" in command(old, schema, status=2)
    # An id that nobody can read is no reason to stop. The module beside it has the same name.
    source.write_text('raise AssertionError("net.tested")')
    said = command(old, schema, status=0)
    assert "FITS  net.tested" in said and "Warning · Cannot read the id in" in said and "net_tested.py" in said
    source.write_text(good)
    # It cannot tell whether these are rules that the change breaks.
    for name, why in (("gone.py", "cannot be read"), ("gone.ts", "cannot be read"), ("new.ts", "not compiled")):
        file = old / "rules" / name
        file.write_text("") if why == "not compiled" else file.symlink_to("nowhere")
        said = command(old, schema, status=2)
        assert f"{name} ({why})" in said or ("Cannot read" in said and name in said and why == "cannot be read")
        file.unlink()
    command(old, schema, status=0)
    layout = printed("layout", tmp_path / "new/schema.toml")
    module = (old / "rules/net_tested.wasm").read_bytes()
    with pytest.raises(ValueError, match="another schema"):
        core.Fuzzer(layout, [module], [], {})
    schema.write_text(edit)
    assert "another schema" in command(old, schema, status=2)
