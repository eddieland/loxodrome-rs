"""Compare the same eight rules, including passes, gaps, trials and profile overrides."""

import json
import shutil
from contextlib import closing
from copy import copy
from importlib import import_module
from pathlib import Path

from loxodrome.rules import core, settings
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.run import Map

from example.judge import judge
from tests.test_settings_decorator import MAP, PARK, command

PLAIN = Path("tests/plain/rules")
MAPS = ("results", "rides", "tethers", "three", "single", "chutes", "say-more", "strip")
REFIT = '["chute.run"]\nversion=1\nwhy="Refit"\nmax_start_mm=1800\nmax_end_mm=220\nmin_run_mm=700'
Module = tuple[str, bytes, str | None, str]


def paired() -> tuple[Use, Use]:
    old = Use(PARK)
    new = copy(old)
    new.rules = []
    for file in sorted(PLAIN.glob("*.py")):
        source = settings.read(file)
        module = import_module(".".join(file.with_suffix("").parts))
        new.rules.append(Loaded(module, file, source))
    old.rules = [old.rule(one.rule.id) for one in new.rules]
    assert len(old.rules) == 8
    assert sum(len(one.examples) for one in new.rules) == 40
    return old, new


def build(use: Use, tmp: Path) -> list[Module]:
    modules = []
    for rule in use.rules:
        said, out = tmp / "said.json", tmp / "rule.wasm"
        said.write_text(rule.said(use.schema))
        flags = ["--kinds", use.schema.module.__name__, str(rule.file), str(said), str(out)]
        assert not core.command("compile", flags)
        wasm = out.read_bytes()
        host = core.WatchRule(use.schema.layout, wasm, [], 1)
        host.lay(use.schema.layout, "", "")
        assert host.check(use.schema.layout, core.rule_section(wasm)) == [(e.name, []) for e in rule.examples]
        modules.append((rule.file.with_suffix(".wasm").name, wasm, rule.source, ""))
    return modules


def interpreted(use: Use, rows: str, profile: str) -> bytes:
    report = judge(use, rows, profile, record_passes=True)
    assert not report["stopped"] and not report["tried"]["stopped"]
    for rule in use.rules:
        entry = report["builds"][rule.rule.id]
        assert entry["source"] == rule.source
        entry["source"] = ""
    return json.dumps(report, ensure_ascii=False).encode()


def compiled(on: Map, profile: str, modules: list[Module]) -> bytes:
    on.use()
    run = core.Kept.capture(on.schema.layout, profile, "", True, modules, None)
    raw = run.output(False)[1]
    report = json.loads(raw)
    assert not report["stopped"] and not report["tried"]["stopped"]
    # A rebuilt guest has its own digest as well as the digest of the Python file.
    # Verify both, then compare the original bytes, retaining every other field.
    for _, wasm, source, _ in modules:
        name = json.loads(core.rule_section(wasm))["rule"]["id"]
        entry = report["builds"][name]
        assert entry["source"] == source and entry["module"] == core.digest(wasm)
        for key in ("source", "module"):
            raw = raw.replace(json.dumps(entry[key]), json.dumps(name + "." + key))
    return raw.encode()


def test_park_reports(tmp_path: Path) -> None:
    old, new = paired()
    before, after = build(old, tmp_path), build(new, tmp_path)
    for name in MAPS:
        rows = (PARK / f"{name}.json").read_text()
        with closing(Map.of_rows(old.schema, rows)) as on:
            for profile in ("", (PARK / "room.toml").read_text(), REFIT):
                python = interpreted(new, rows, profile)
                guest = compiled(on, profile, after)
                assert interpreted(old, rows, profile) == python, (name, profile)
                assert compiled(on, profile, before) == guest, (name, profile)
                # The two hosts add different build and map metadata.
                reported, sandboxed = json.loads(python), json.loads(guest)
                for key in ("passed", "pass_readings", "findings", "gaps", "not_in_data", "tried", "notes"):
                    assert reported.get(key) == sandboxed.get(key), (name, profile, key)


def test_a_corner_is_part_of_itself() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "post": [{"id": "P", "geometry": [0, 0]}],
        "slide": [{"id": "S", "geometry": [[0, 0], [9000, 0]], "posts": ["P"], "corner": "A"}],
        "net": [],
        "corner": [{"id": "A", "part_of": "A"}],
    }
    for use in paired():
        use.rules = [use.rule("post.depth")]
        [finding] = judge(use, rows)["findings"]
        assert (finding["measured"], finding["bound"]) == (4, "lower")


def test_signature_locations(tmp_path: Path) -> None:
    folder = tmp_path / PARK
    (folder / "rules").mkdir(parents=True)
    source = PLAIN / "post_tether.py"
    shutil.copy(source, folder / "rules")
    shutil.copy(PARK / "schema.toml", folder)
    shutil.copy(PARK / "tethers.json", folder)
    command(tmp_path, "check", PARK)
    [hit] = json.loads(command(tmp_path, "find", PARK, "--words", "reach", "--json"))["rules"]
    reason = hit["excerpt"]
    assert reason["field"] == "why"
    result = json.loads(command(tmp_path, "explain", "post.tether/S/Q", PARK, *MAP, "--json"))
    [limit] = result["occurrences"][0]["ends"][0]["cases"][0]["limits"]
    for location, expected in [(reason, "reach"), (limit["source"], "mm(1500)")]:
        assert Path(location["file"]) == PARK / "rules" / source.name
        assert expected in source.read_text().splitlines()[location["line"] - 1]
