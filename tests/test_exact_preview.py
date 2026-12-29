"""Compare the preview with two independent builds on the same park gates."""

import json
import subprocess
import sys
from pathlib import Path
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


def test_preview_compiles_the_formatted_copy(tmp_path: Path) -> None:
    gate_cases(tmp_path, "wide")
    source = tmp_path / "rules/wide.py"
    original = source.read_text().replace("return Measured(gate.width)", "return Measured(gate.width);")
    source.write_text(original)
    report = json.loads(run(tmp_path, PREVIEW, "--json"))
    assert source.read_text() == original
    assert report.pop("exact_preview")["rules"][0]["changes"][0]["key"] == "gate.wide/near"
    assert report == json.loads(run(tmp_path, "--json"))
    assert "gate.wide/over" in [f["key"] for f in report["findings"]]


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
