"""Compare the preview with two independent builds on the same park gates."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest

SCHEMA = """
name = "park"
version = 1
crs = "OGC:CRS84"
limits_by = ["staffed"]

[quantity.Angle]
units = { mdeg = 1, deg = 1000 }

[kind.Gate]
about = "A park gate."
[kind.Gate.geometry]
holds = "point"
required = true
about = "Centre of the gate."
[kind.Gate.width]
holds = "Length"
unit = "mm"
about = "Width of the opening."
[kind.Gate.turn]
holds = "Angle"
unit = "deg"
about = "Turn of the latch."
[kind.Gate.staffed]
holds = "yes or no"
about = "Is an attendant present?"
"""

ARGS = ["judge", ".", "--map", "map.json"]
PREVIEW = "--preview-exact"


def run(root: Path, *args: str, code: int = 4) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", *ARGS, *args], cwd=root, capture_output=True, text=True
    )
    assert result.returncode == code, (result.stderr, result.stdout)
    return result.stdout


def gates(root: Path) -> None:
    (root / "schema.toml").write_text(SCHEMA)
    (root / "rules").mkdir()
    rows = [
        dict(id=str(i), geometry=[i, 0], width=width, turn=90 + (i % 3 - 1) / 5, staffed=False)
        for i, width in enumerate([999.8, 1000, 1000.2, 1228, 1230, 1232, 1233.8, 1234, 1234.2, 1237.8, 1238, 1238.2])
    ]
    rows += [
        dict(id="help", geometry=[20, 0], width=1400.2, staffed=True),
        dict(id="unknown", geometry=[21, 0], width=1234.2),
        dict(id="missing", geometry=[22, 0]),
    ]
    (root / "map.json").write_text(
        json.dumps(dict(crs="OGC:CRS84", units={"gate": {"width": "mm", "turn": "deg"}}, gate=rows))
    )


def rules(root: Path, exact: bool, only: tuple[str, ...] = ()) -> None:
    for name, sense, unit, edge, good, bad in [
        ("wide", "AtMost", "mm", 1234, [1234], [1235]),
        ("narrow", "AtLeast", "cm", 123, [123], [122]),
        ("below", "Below", "m", 1, [0], [1]),
        ("above", "Above", "deg", 90, [91], [90]),
        ("band", "Band", "mm", 1234, [1234, 1238], [1235, 1237]),
        ("spare", "AtMost", "mm", 1600, [1600], [1601]),
    ]:
        if only and name not in only:
            continue
        field, quantity = ("turn", "Angle") if unit == "deg" else ("width", "Length")
        limit = f"edge_{unit}"
        upper = ', "top_mm"' if name == "band" else ""
        mode = ", exact=True" if exact else ""
        source = f'''from loxodrome.rules import {sense}, Example, Measured, draw, fails, rule
from kinds import Gate
{"from kinds import Angle" if unit == "deg" else "from loxodrome.rules import Length"}

@rule("gate.{name}", version=1, limit={sense}("{limit}"{upper}, {quantity}{mode}))
def gate_{name}(gate: Gate) -> Measured:
    """Check the park gate."""
    return Measured(gate.{field})

EXAMPLES = [
'''
        for value in good + bad:
            reading = f'{quantity}({value}, "{unit}")'
            expected = f', fails("G", {reading}, at=(0, 0))' if value in bad else ""
            source += (
                f'    Example("{value}", [draw(Gate, "G", [(0, 0)], {field}={reading}, staffed=False)]{expected}),\n'
            )
        (root / f"rules/{name}.py").write_text(source + "]\n")
        settings = f'severity = "warning"\n{limit} = {edge}\nwhy = "Leave room at the gate"\n'
        if name == "wide":
            settings += "range = [1000, 1500]\nexcept = [{where={staffed=true}, edge_mm=1400}]\n"
        if name == "band":
            settings += 'numbers = { top_mm = {value=1238, why="Upper edge"} }\n'
        if name == "above":
            settings += "trial = true\n"
        (root / f"rules/{name}.toml").write_text(settings)


def verdicts(report: dict[str, Any]) -> dict[str, str]:
    result = {}
    for group in (report, report["tried"]):
        for key in group["passed"]:
            result[key] = "pass"
        for field, status in [("findings", "finding"), ("gaps", "gap")]:
            for item in group[field]:
                result[item["key"]] = status
    return result


def test_every_change_and_no_other(tmp_path: Path) -> None:
    gates(tmp_path)
    rules(tmp_path, exact=False)
    saved = {p: p.read_bytes() for p in (tmp_path / "rules").iterdir()}
    text = run(tmp_path, PREVIEW)
    assert all(p.read_bytes() == before for p, before in saved.items())
    assert "1234.2 mm rounds to 1234 mm" in text
    assert "no changes" in text and "no guarantee" in text
    assert "gate.above (trial)" in text
    args = ["--record-passes", "--json"]
    plain = run(tmp_path, *args)
    report = json.loads(run(tmp_path, PREVIEW, "--jobs", "2", *args))
    preview = report.pop("exact_preview")
    assert report == json.loads(plain)
    assert run(tmp_path, *args) == plain
    assert preview["unavailable"] == []
    by_rule = {r["rule"]: r for r in preview["rules"]}
    assert len(by_rule) == 6
    assert by_rule["gate.spare"]["limits"][0]["changed"] == 0
    assert by_rule["gate.above"]["trial"]
    assert all(r["gaps"] for r in by_rule.values())
    changes = {c["key"]: c for r in by_rule.values() for c in r["changes"]}
    assert len(changes) == sum(len(r["changes"]) for r in by_rule.values())
    assert changes["gate.wide/help"]["limits"][0]["value"] == 1400
    assert changes["gate.wide/unknown"]["exact"]["status"] == "gap"
    assert changes["gate.band/9"]["limits"][0]["upper"]["value"] == 1238
    assert {v["limits"][0]["unit"] for v in changes.values()} == {"mm", "cm", "m", "deg"}

    profile = tmp_path / "review.toml"
    profile.write_text('["gate.wide"]\nversion=1\nwhy="Wider gate"\nedge_mm=1238\n')
    profiled = json.loads(run(tmp_path, PREVIEW, "--profile", "review.toml", "--json"))
    [wide] = [r for r in profiled["exact_preview"]["rules"] if r["rule"] == "gate.wide"]
    assert [(c["key"], c["limits"][0]["value"]) for c in wide["changes"]] == [
        ("gate.wide/11", 1238),
        ("gate.wide/help", 1400),
    ]
    rules(tmp_path, exact=True)
    before = verdicts(report)
    other = json.loads(run(tmp_path, *args))
    after = verdicts(other)
    assert before.keys() == after.keys()
    assert {key: (c["before"]["status"], c["exact"]["status"]) for key, c in changes.items()} == {
        key: (before[key], after[key]) for key in before if before[key] != after[key]
    }
    for group in (other, other["tried"]):
        for finding in group["findings"]:
            if finding["key"] in changes:
                [limit] = changes[finding["key"]]["limits"]
                assert limit["measured"] == finding["measured"]
                assert limit["value"] == finding["limit"]["value"]


def test_unavailable_and_unobserved_are_never_unchanged(tmp_path: Path) -> None:
    gates(tmp_path)
    rules(tmp_path, exact=False)
    (tmp_path / "rules/below.py").write_text("def incomplete(")
    (tmp_path / "rules/old.wasm").write_bytes(b"no rule section")
    (tmp_path / "map.json").write_text('{"crs":"OGC:CRS84","gate":[]}')
    preview = json.loads(run(tmp_path, PREVIEW, "--json", code=1))["exact_preview"]
    assert {r["file"] for r in preview["unavailable"]} == {"rules/below.py"}
    assert len(preview["rules"]) == 5
    assert all(r["compared"] == 0 and r["limits"][0]["changed"] is None for r in preview["rules"])
    assert "no readings to compare" in run(tmp_path, PREVIEW, code=1)
    for flag in ["--spill", "--keep"]:
        assert run(tmp_path, PREVIEW, flag, "park.lox", code=2) == ""
        assert not (tmp_path / "park.lox").exists()


def gate_cases(root: Path, *names: str) -> None:
    gates(root)
    rules(root, False, names)
    data = json.loads((root / "map.json").read_text())
    data["gate"] = [
        dict(id=name, width=width, staffed=False, geometry=[i, 0])
        for i, (name, width) in enumerate([("near", 1234.2), ("over", 1235), ("far", 1300.2)])
    ]
    (root / "map.json").write_text(json.dumps(data))


def compile_wide(root: Path, name: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "compile", "rules/wide.py", "--out", f"rules/{name}.wasm"],
        cwd=root,
        check=True,
    )


def test_preview_ignores_unrelated_compiled_rules(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide", "spare")
    compile_wide(tmp_path, "wide")
    (tmp_path / "rules/wide.py").unlink()
    ordinary = json.loads(run(tmp_path, "--json", code=0))
    report = json.loads(run(tmp_path, "--json", PREVIEW, code=0))
    preview = report.pop("exact_preview")
    assert report == ordinary
    assert [r["rule"] for r in preview["rules"]] == ["gate.spare"]


@pytest.mark.parametrize("jobs", ["1", "4"])
def test_backup_cannot_replace_a_source_rule(tmp_path: Path, jobs: str) -> None:
    gate_cases(tmp_path, "wide")
    compile_wide(tmp_path, "backup")
    (tmp_path / "rules/backup.toml").write_text('severity="warning"\nedge_mm=1300\nwhy="Wider opening"\n')
    args = ["--json", "--record-passes", "--jobs", jobs]
    ordinary = json.loads(run(tmp_path, *args))
    assert {f["key"] for f in ordinary["findings"]} == {"gate.wide/over", "gate.wide/far"}
    report = json.loads(run(tmp_path, PREVIEW, *args))
    preview = report.pop("exact_preview")
    assert report == ordinary
    assert not preview["unavailable"]
    [rule] = preview["rules"]
    assert [(c["key"], c["limits"][0]["value"]) for c in rule["changes"]] == [("gate.wide/near", 1234)]


def test_preview_compiles_the_formatted_source(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide")
    source = tmp_path / "rules/wide.py"
    original = source.read_text().replace("return Measured(gate.width)", "return Measured(gate.width);")
    original = original.replace('Example("1234",', 'Example("Entrée",')
    source.write_text(original)
    report = json.loads(run(tmp_path, PREVIEW, "--json"))
    assert source.read_text() == original
    assert report.pop("exact_preview")["rules"][0]["changes"][0]["key"] == "gate.wide/near"
    assert report == json.loads(run(tmp_path, "--json"))
    assert "gate.wide/over" in [f["key"] for f in report["findings"]]
    # Compare with an independent compile that runs Ruff on disk.
    compile_wide(tmp_path, "wide")
    assert (tmp_path / "rules/wide.wasm").read_bytes() == (tmp_path / "target/try/wide.wasm").read_bytes()
    assert report == json.loads(run(tmp_path, "--json"))


def test_make_zero_disables_preview(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide", "spare")
    compile_wide(tmp_path, "wide")
    (tmp_path / "rules/wide.py").unlink()
    makefile = Path(__file__).resolve().parents[1] / "Makefile"
    command = ["make", "-s", "-f", str(makefile), "judge", "use=.", "map=map.json", "json=1"]
    command.append(f"lox={sys.executable} -m loxodrome.rules.command $(1) --make")
    plain = subprocess.check_output(command, cwd=tmp_path)
    assert subprocess.check_output([*command, "preview_exact=0"], cwd=tmp_path) == plain
    assert "exact_preview" in json.loads(subprocess.check_output([*command, "preview_exact=1"], cwd=tmp_path))


def test_short_profile_still_selects_the_profile(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide")
    (tmp_path / "local.toml").write_text('["gate.wide"]\nversion=1\nwhy="Wider opening"\nedge_mm=1400\n')
    plain = run(tmp_path, "--profile", "local.toml", "--json", code=0)
    assert run(tmp_path, "--pr", "local.toml", "--json", code=0) == plain


# Observe the bytes actually handed to the host. A matching report digest
# alone cannot prove the preview did not replace an ordinary cached module.
CAPTURE = """
from pathlib import Path
from loxodrome.rules import command, core
original = core.command
def observe(name, args, *rest, **kwargs):
    if name == "judge":
        for path in args:
            if path.endswith(".wasm"):
                built = kwargs.get("modules") or {}
                data = built[path] if path in built else Path(path).read_bytes()
                (Path("../seen") / Path(path).name).write_bytes(data)
    return original(name, args, *rest, **kwargs)
core.command = observe
raise SystemExit(command.main())
"""


@pytest.mark.parametrize(
    "case",
    ["external", "duplicate", "sibling", "recursive", "settings", "mypy", "cwd", "duplicate rounded"],
)
def test_original_inputs_and_isolated_outputs(tmp_path: Path, case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "park"
    root.mkdir()
    seen = tmp_path / "seen"
    seen.mkdir()
    linked = case.startswith("duplicate")
    names = ("spare",) if case == "external" else ("wide", "spare") if linked else ("wide",)
    gate_cases(root, *names)
    rounded = case.endswith("rounded")
    rules(root, not rounded, names)
    data = json.loads((root / "map.json").read_text())
    data["gate"].append(dict(id="missing", geometry=[4, 0], staffed=False))
    (root / "map.json").write_text(json.dumps(data))
    wide = root / "rules/wide.py"
    if linked or case == "external":
        spare = root / "rules/spare.py"
        outside = tmp_path / "spare.py"
        spare.rename(outside)
        if linked:
            outside.write_text(outside.read_text().replace('@rule("gate.spare",', 'ID = "gate.wide"\n\n@rule(ID,'))
        spare.symlink_to(outside)
    else:
        if case == "sibling":
            shared = root / "shared"
            shared.mkdir()
            (shared / "wide.txt").write_text("Gate width")
            wide.rename(shared / wide.name)
            wide.symlink_to("../shared/wide.py")
            label = 'Path(__file__).with_suffix(".txt").read_text()'
        elif case == "recursive":
            (root / "examples").mkdir()
            (root / "examples/gates.txt").write_text("Gate width")
            label = 'next(Path(".").rglob("gates.txt")).read_text()'
        elif case == "settings":
            label = 'str(Path("rules/wide.toml").resolve().relative_to(Path.cwd()))'
        elif case == "mypy":
            common = tmp_path / "common"
            common.mkdir()
            (common / "labels.pyi").write_text("label: str\n")
            monkeypatch.setenv("MYPYPATH", "../common")
            label = 'Path("gate").name'
            wide.write_text(
                "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import labels as labels\n" + wide.read_text()
            )
        else:
            label = "Path.cwd().name"
        wide.write_text("from pathlib import Path\n" + wide.read_text().replace('Example("1234",', f"Example({label},"))
    args = ["--json", "--record-passes"]
    code = 1 if linked or case == "external" else 4
    original = {path: path.read_bytes() for path in (root / "rules").glob("*.py")}
    ordinary = json.loads(run(root, *args, code=code))
    cache = root / "target/try"

    def saved() -> dict[str, tuple[bytes, int]]:
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in cache.iterdir() if p.is_file()}

    baseline = saved()
    for path, source in original.items():
        path.write_bytes(source)
    if case != "external":
        assert len(ordinary["findings"]) == (2 if rounded else 3)
        assert len(ordinary["gaps"]) == 1
    if code == 1:
        assert len(ordinary["stopped"]) == 1 and "spare.py" in ordinary["stopped"][0]["file"]
    for jobs in ["1", "4"] if linked or case == "cwd" else ["1"]:
        for module in seen.iterdir():
            module.unlink()
        result = subprocess.run(
            [sys.executable, "-c", CAPTURE, *ARGS, *args, PREVIEW, "--jobs", jobs],
            cwd=root,
            capture_output=True,
            text=True,
        )
        assert result.returncode == code, (result.stderr, result.stdout)
        report = json.loads(result.stdout)
        preview = report.pop("exact_preview")
        assert report == ordinary
        changes = [c["key"] for r in preview["rules"] for c in r["changes"]]
        assert changes == (["gate.wide/near"] if rounded else [])
        assert saved() == baseline
        assert all(path.read_bytes() == source for path, source in original.items())
        assert {p.name: p.read_bytes() for p in seen.iterdir()} == {
            name: contents for name, (contents, _) in baseline.items() if name.endswith(".wasm")
        }


def test_preview_uses_fresh_measure_without_installing_it(tmp_path: Path) -> None:
    park = Path("tests/park")
    (tmp_path / "rules").mkdir()
    (tmp_path / "measures").mkdir()
    for name in ("schema.toml", "rules/chute_drops.toml", "measures/Cargo.toml"):
        (tmp_path / name).write_bytes((park / name).read_bytes())
    (tmp_path / "map.json").write_bytes((park / "chutes.json").read_bytes())
    source = (park / "rules/chute_drops.py").read_text().replace("tests.park.kinds", "kinds")
    (tmp_path / "rules/chute_drops.py").write_text(
        source.replace('AtMost("max_drop_mm", Length)', 'AtMost("max_drop_mm", Length, exact=True)')
    )
    # Use the real park build from make test in place of running Cargo again.
    module = Path("measures/park-measures.wasm")
    (tmp_path / "Makefile").write_text(
        f"include {Path('Makefile').resolve()}\n"
        "measure_out ?= $(1)/measures/$(2).wasm\n"
        f"measures = cp {(park / module).resolve()} $(call measure_out,$(1),$(2))\n"
    )
    args = ["--make", "--json", "--record-passes"]
    ordinary = json.loads(run(tmp_path, *args, code=0))
    assert ordinary["findings"] and ordinary["gaps"] and not ordinary["stopped"]
    cached = tmp_path / module
    assert cached.read_bytes() == (park / module).read_bytes()
    cached.unlink()
    for previous in [None, b"old module"]:
        if previous:
            cached.write_bytes(previous)
        report = json.loads(run(tmp_path, *args, PREVIEW, code=0))
        assert not report.pop("exact_preview")["rules"][0]["changes"]
        assert report == ordinary
        assert (cached.read_bytes() if cached.exists() else None) == previous


def test_typescript_output_path_is_one_argument(monkeypatch: pytest.MonkeyPatch) -> None:
    # If a redirection splits at the space, it truncates the ordinary module.
    source = Path("example/playground")
    with TemporaryDirectory(dir="target", prefix="pine_") as project:
        root = Path(project).resolve().relative_to(Path.cwd())
        (root / "rules").mkdir()
        for name in ("schema.toml", "words.ts"):
            shutil.copyfile(source / name, root / name)
        for suffix in ("ts", "toml"):
            shutil.copyfile(source / f"rules/swing_room.{suffix}", root / f"rules/pine.{suffix}")
        park = json.loads(Path("example/data/playground.json").read_text())
        park["swing"] = [dict(park["swing"][1], id=f"S{i}") for i in range(225)] + [park["swing"][3]]
        rows = root / "map.json"
        rows.write_text(json.dumps(park))
        cache = Path("target/try") / root
        cache.mkdir(parents=True)
        try:
            cmd = [
                sys.executable,
                "-m",
                "loxodrome.rules.command",
                "judge",
                str(root),
                "--map",
                str(rows),
                "--make",
                "--json",
            ]
            ordinary = json.loads(subprocess.check_output(cmd))
            assert len(ordinary["findings"]) == 225 and len(ordinary["gaps"]) == 1
            module = cache / "pine.wasm"
            saved = module.read_bytes()
            scratch = cache / "pine.wasm temp"
            scratch.mkdir()
            monkeypatch.setenv("TMPDIR", str(scratch.resolve()))
            result = subprocess.run([*cmd, PREVIEW], capture_output=True, text=True)
            assert module.read_bytes() == saved
            assert result.returncode == 0, result.stderr
            preview = json.loads(result.stdout)
            preview.pop("exact_preview")
            assert preview == ordinary
        finally:
            shutil.rmtree(cache)


def gate_with_gap(root: Path) -> Path:
    gate_cases(root, "wide")
    data = json.loads((root / "map.json").read_text())
    data["gate"].append(dict(id="missing", geometry=[4, 0], staffed=False))
    (root / "map.json").write_text(json.dumps(data))
    return root / "rules/wide.py"


@pytest.mark.parametrize("case", ["generated", "self", "dependency"])
def test_same_inputs_at_import(tmp_path: Path, case: str) -> None:
    root = tmp_path / "park"
    root.mkdir()
    seen = tmp_path / "seen"
    seen.mkdir()
    wide = gate_with_gap(root)
    prefix = "from pathlib import Path\n"
    if case == "generated":
        label = 'str(next(Path(".").rglob("schema.json")))'
    elif case == "self":
        label = "str(len(Path(__file__).read_bytes()))"
    else:
        (root / "rules/labels.py").write_text('LABEL = "Gate";\n\ndef name() -> str:\n    return LABEL;\n')
        prefix = "from rules.labels import LABEL\n"
        label = "LABEL"
    wide.write_text(prefix + wide.read_text().replace('Example("1234",', f"Example({label},"))
    original = {p: p.read_bytes() for p in wide.parent.glob("*.py")}
    args = ["--json", "--record-passes"]
    code = 1 if case == "dependency" else 4
    cold = subprocess.run(
        [sys.executable, "-c", CAPTURE, *ARGS, *args, PREVIEW], cwd=root, capture_output=True, text=True
    )
    assert cold.returncode == code, (cold.stderr, cold.stdout)
    preview = json.loads(cold.stdout)
    module = root / "target/try/wide.wasm"
    assert not module.exists()
    ordinary = json.loads(run(root, *args, code=code))
    assert module.read_bytes() == (seen / module.name).read_bytes()
    assert all(p.read_bytes() == data for p, data in original.items())
    assert len(ordinary["findings"]) == 2 and len(ordinary["gaps"]) == 1
    if case == "dependency":
        [stopped] = ordinary["stopped"]
        assert stopped["file"] == "rules/labels.py" and "D103" in stopped["why"]
    preview.pop("exact_preview")
    assert preview == ordinary


@pytest.mark.parametrize("change", ["unused", "semicolon"])
def test_validation_ignores_ruff_metadata_cache(tmp_path: Path, change: str) -> None:
    wide = gate_with_gap(tmp_path)
    if change == "unused":
        wide.write_text(wide.read_text().replace("return Measured", "_unused = gate.width\n    return Measured"))
        before, after = "_unused", "unusedx"
    else:
        wide.write_text(wide.read_text().replace("return Measured(gate.width)", "return Measured(gate.width)  # gate"))
        before, after = "width)  # gate", "width); # gate"
    args = ["--json", "--record-passes"]
    run(tmp_path, *args)
    run(tmp_path, *args)
    stat = wide.stat()
    assert before in wide.read_text()
    wide.write_text(wide.read_text().replace(before, after))
    os.utime(wide, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert wide.stat().st_size == stat.st_size
    code = 1 if change == "unused" else 4
    preview = json.loads(run(tmp_path, *args, PREVIEW, code=code))
    ordinary = json.loads(run(tmp_path, *args, code=code))
    preview.pop("exact_preview")
    assert preview == ordinary
    if change == "unused":
        assert "F841" in ordinary["stopped"][0]["why"]
    else:
        assert len(ordinary["findings"]) == 2 and len(ordinary["gaps"]) == 1


def test_save_after_validation(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide")
    path = tmp_path / "rules/wide.py"
    source = path.read_text()
    data = json.loads((tmp_path / "map.json").read_text())
    data["gate"] = data["gate"][:1]
    (tmp_path / "map.json").write_text(json.dumps(data))
    script = """
from pathlib import Path
from loxodrome.rules import build, command
validate = build._validate
def save(*args, **kwargs):
    status = validate(*args, **kwargs)
    path = Path("rules/wide.py")
    text = path.read_text()
    if "exact=True" not in text:
        path.write_text(text.replace('AtMost("edge_mm", Length)', 'AtMost("edge_mm", Length, exact=True)'))
    return status
build._validate = save
raise SystemExit(command.main())
"""
    reports = []
    for flags in ([], [PREVIEW]):
        path.write_text(source)
        result = subprocess.run(
            [sys.executable, "-c", script, *ARGS, "--json", *flags], cwd=tmp_path, capture_output=True, text=True
        )
        assert result.returncode == 4, (result.stderr, result.stdout)
        report = json.loads(result.stdout)
        report.pop("exact_preview", None)
        assert [f["key"] for f in report["findings"]] == ["gate.wide/near"]
        reports.append(report)
    assert reports[0] == reports[1]


def test_save_during_import_refuses_a_mixed_build(tmp_path: Path) -> None:
    wide = gate_with_gap(tmp_path)
    # Simulate an editor saving while the example is being evaluated.
    script = """
from pathlib import Path
from loxodrome.rules import command
from loxodrome.rules.load import Use
collect = Use.collect
def save(*args, **kwargs):
    loaded = collect(*args, **kwargs)
    path = Path("rules/wide.py")
    path.write_text(path.read_text().replace("Check the park gate.", "Measure this opening."))
    return loaded
Use.collect = staticmethod(save)
raise SystemExit(command.main())
"""
    for flags in ([], [PREVIEW]):
        original = wide.read_text()
        result = subprocess.run(
            [sys.executable, "-c", script, *ARGS, "--json", *flags], cwd=tmp_path, capture_output=True, text=True
        )
        assert result.returncode == 2 and not result.stdout
        assert "rules/wide.py changed during import" in result.stderr
        assert not (tmp_path / "target/try/wide.wasm").exists()
        wide.write_text(original)


def test_one_read_per_selected_rule(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide", "spare")
    wide = tmp_path / "rules/wide.py"
    wide.write_text("import kinds\n" + wide.read_text().replace("draw(Gate,", "draw(kinds.Gate,"))
    spare = tmp_path / "rules/spare.py"
    spare.write_text(spare.read_text() + '\nx: int = "park"\n')
    script = """
import sys
from pathlib import Path
from loxodrome.rules import command
from collections import Counter
reads = Counter()
def count(event, args):
    if event == "open" and isinstance(args[0], str):
        path = Path(args[0])
        if path.name in {"wide.py", "spare.py"}:
            reads[path.name] += 1
sys.addaudithook(count)
status = command.main()
if reads != {"wide.py": 1, "spare.py": 1}:
    raise SystemExit(f"unexpected reads {reads}")
raise SystemExit(status)
"""
    for flags in ([], [PREVIEW]):
        result = subprocess.run(
            [sys.executable, "-c", script, *ARGS, "--json", *flags], cwd=tmp_path, capture_output=True, text=True
        )
        assert result.returncode == 1 and "unexpected reads" not in result.stderr, result.stderr
        report = json.loads(result.stdout)
        assert [s["rule"] for s in report["stopped"]] == ["gate.spare"], result.stderr
        assert list(report["builds"]) == ["gate.wide"]


def test_judge_preserves_edited_kinds_in_both_modes(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide")
    kinds = tmp_path / "kinds.py"
    local = b"# Park notes\n"
    kinds.write_bytes(local)
    errors = []
    for flags in ([], [PREVIEW]):
        result = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", *ARGS, "--json", *flags],
            cwd=tmp_path,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 2 and not result.stdout
        assert "kinds.py differs from the schema" in result.stderr
        assert kinds.read_bytes() == local
        errors.append(result.stderr)
    assert errors[0] == errors[1]


def test_preview_preserves_map_refusal_and_advice(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide")
    rows = tmp_path / "map.json"
    rows.write_text(rows.read_text().replace("1300.2", "1e999"))
    results = []
    for flags in ([], [PREVIEW]):
        result = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.command", *ARGS, *flags], cwd=tmp_path, capture_output=True
        )
        assert result.returncode == 3
        assert b"map.json" in result.stderr and b"gate row 3" in result.stderr
        results.append((result.stdout, result.stderr))
    assert results[0] == results[1]
