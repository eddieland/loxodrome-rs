"""Opt-in range tests. Run from a checkout with make measures types, then

    uv run --locked --with numpy python -m pytest -q tests/ranges.py

The format 3 probe reproduces an unsafe verdict. Run with --runxfail to
see the unmet requirements for the next layout.
"""

import json
import subprocess
from contextlib import ExitStack, closing
from copy import copy
from pathlib import Path
from struct import pack
from typing import Any

import pytest
from loxodrome.ext.tables import Table, open_map
from loxodrome.rules import Schema, SchemaError, core
from loxodrome.rules.load import Use, printed, schema_at
from loxodrome.rules.run import Live, Map

PLAY = Path("example/playground")
CRS = "OGC:CRS84"
SEATS = {"A": 5, "B": -1, "C": 6, "D": 0}
BEAM = [[0, 0], [90000, 0]]


def test_unchanged_playground() -> None:
    file = PLAY / "schema.toml"
    layout = json.loads(printed("layout", file))
    assert (layout["format"], layout["digest"]) == (3, "1330dd2a8a5d83a0")
    assert "range" not in layout["kinds"][0]["properties"][1]
    # Exact printed bytes at f979235, including the generated headings.
    languages = ("python", "rust", "typescript")
    assert [core.digest(printed(lang, file).encode()) for lang in languages] == [
        "a4f43f5eb6534557",
        "dcafa4ffd44c8f7e",
        "7debf54eddf78820",
    ]


@pytest.fixture(scope="module", params=["py", "rs", "ts"])
def room(request: pytest.FixtureRequest) -> bytes:
    rule = PLAY / f"rules/swing_room.{request.param}"
    subprocess.run(["make", "-s", "module", f"rule={rule}"], check=True)
    return (Path("target/try") / PLAY / "swing_room.wasm").read_bytes()


def packed(schema: Schema, path: Path, block: bytearray) -> Path:
    digest = json.loads(schema.layout)["digest"].encode()
    path.write_bytes(b"LOXROW1\n" + digest + pack("<I", len(block)) + block + pack("<I", 0))
    return path


def judge(schema: Schema, module: bytes, via: str, path: Path) -> dict[str, Any]:
    def run(rows: str | Path | None) -> dict[str, Any]:
        modules: list[tuple[str, bytes, str | None, str]] = [("swing_room.wasm", module, None, "")]
        kept = core.Kept.capture(schema.layout, "", "", True, modules, rows)
        report: dict[str, Any] = json.loads(kept.output(False)[1])
        assert not report["stopped"] and not report["problems"]
        return report

    if via == "rows":
        swings = [dict(id=k, seats=n, geometry=BEAM, age_group="all") for k, n in SEATS.items()]
        return run(json.dumps(dict(crs=CRS, swing=swings)))
    if via == "tables":
        columns: dict[str, Any] = dict(id=list(SEATS), seats=list(SEATS.values()), age_group=["all"] * len(SEATS))
        columns["geometry"] = [[(0, 0), (0.00009, 0)]] * len(SEATS)
        with closing(open_map(schema, swing=Table(columns, crs=CRS))):
            return run(None)
    assert via == "packed"
    block = bytearray([0])
    for key, n in SEATS.items():
        block += pack("<IcIqqqq", 1, key.encode(), 2, *BEAM[0], *BEAM[1])
        block += pack("<BdBI3s", 2, n, 2, 3, b"all")
    return run(packed(schema, path, block))


@pytest.mark.parametrize("via", ["rows", "tables", "packed"])
def test_format_three_loses_the_finding(room: bytes, via: str, tmp_path: Path) -> None:
    # Simulate a new writer. The Rust probe computes this digest from the
    # extended layout. Only the matching declaration changes in the module.
    schema = copy(schema_at(PLAY))
    layout = json.loads(schema.layout)
    layout["kinds"][0]["properties"][1]["range"] = {"at_least": 0, "at_most": 5}
    old = layout["digest"].encode()
    layout["digest"] = "24895d7803c7e8cc"
    schema.layout = json.dumps(layout)
    assert room.count(old) == 1
    paired = room.replace(old, layout["digest"].encode())
    assert json.loads(core.rule_section(paired))["schema"] == layout["digest"]
    report = judge(schema, paired, via, tmp_path / "swings.lox")
    assert report["passed"] == ["swing.room/A", "swing.room/C"]
    assert [f["key"] for f in report["findings"]] == ["swing.room/B"]
    assert not report["gaps"]


def proposal(path: Path, source: str) -> Path:
    path.write_text(source)
    try:
        printed("layout", path)
    except SchemaError as error:
        if 'a property has no "range"' in str(error):
            pytest.xfail("The current reader refuses range. A safe layout needs a new format.")
        raise
    return path


def bounded(ends: str) -> str:
    holds = 'holds = "whole number"'
    return (PLAY / "schema.toml").read_text().replace(holds, f"{holds}\nrange = {{ {ends} }}")


def test_declarations_and_digest(tmp_path: Path) -> None:
    file = tmp_path / "schema.toml"

    def digest(ends: str) -> str:
        proposal(file, bounded(ends))
        layout = json.loads(printed("layout", file))
        assert layout["format"] == 4
        return str(layout["digest"])

    both = digest("at_least = 0, at_most = 5")
    assert both == digest("at_most = 5, at_least = 0")
    assert len({both, digest("at_least = 0"), digest("at_most = 5"), digest("at_most = 4"), "1330dd2a8a5d83a0"}) == 5
    digest("at_least = -2, at_most = -2")
    for bad in (
        "",
        "at_least = 2, at_most = 1",
        "at_most = 0.5",
        "at_least = true",
        "max = 1",
        "at_least = 9007199254740992",
    ):
        file.write_text(bounded(bad))
        with pytest.raises(SchemaError, match=r"schema.toml:18:"):
            printed("layout", file)
    for name in ("number", "yes or no", "text"):
        file.write_text(bounded("at_least = 0").replace("whole number", name))
        with pytest.raises(SchemaError, match="range"):
            printed("layout", file)


def test_only_readers_lose_a_verdict(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "swings"
    rules = folder / "rules"
    rules.mkdir(parents=True)
    proposal(folder / "schema.toml", bounded("at_least = 0, at_most = 5"))
    for name in ("words.py", "rules/swing_room.py", "rules/swing_room.toml"):
        (folder / name).write_text((PLAY / name).read_text().replace("example.playground.", "swings."))
    for name, reading in [("beam", "swing.length()"), ("spacing", "swing.length() / swing.seats")]:
        (rules / f"{name}.py").write_text(f'''
from loxodrome.rules import AtLeast, Example, Length, Measured, draw, rule
from swings.kinds import Swing

@rule("swing.{name}", version=1, limit=AtLeast("min_length_mm", Length))
def measure(swing: Swing) -> Measured:
    """Measure the {name}."""
    return Measured({reading})

EXAMPLES = [Example("One seat", [draw(Swing, "S", [(0, 0), (3, 0)], seats=1)])]
''')
        (rules / f"{name}.toml").write_text('min_length_mm = 1000\nseverity = "error"\nwhy = "Room to swing"')
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    park = Use(folder)
    swing = dict(id="S", geometry=BEAM, age_group="all")
    with closing(Map.of_rows(park.schema, dict(crs=CRS, swing=[dict(swing, seats=-1)]))) as on, ExitStack() as stack:
        [bad] = on.findings  # Before any rule runs.
        cause = "schema.out_of_range/S@seats"
        assert (bad["key"], bad["row"]) == (cause, 1)
        live = Live(on, park.rules, record_passes=True)
        for judge in live.judges:
            stack.callback(judge.close)

        def blocked() -> None:
            out = live.outcome()
            assert [f["key"] for f in out.findings] == [cause]
            assert out.passed == ["swing.beam/S"]
            assert [(g["rule"], g["reason"], g["cause"]) for g in out.gaps] == [
                ("swing.room", "out_of_range", cause),
                ("swing.spacing", "out_of_range", cause),
            ]

        blocked()
        live.change(dict(crs=CRS, swing=[dict(swing, seats=6)]))
        blocked()
        live.change(dict(crs=CRS, swing=[dict(swing, seats=5)]))
        fixed = live.outcome()
        assert not fixed.gaps and not fixed.findings
        assert fixed.passed == ["swing.beam/S", "swing.room/S", "swing.spacing/S"]
        live.change(dict(crs=CRS, swing=[swing]))
        assert not on.findings
        assert [g["reason"] for g in live.outcome().gaps] == ["missing_value", "missing_value"]


def test_quantity_in_another_unit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = Path("tests/park/schema.toml").read_text()
    folder = tmp_path / "nets"
    folder.mkdir()
    unit = 'unit = "kg"'
    proposal(folder / "schema.toml", source.replace(unit, unit + "\nrange = { at_most = 250.5 }", 1))
    monkeypatch.chdir(tmp_path)
    schema = schema_at(folder)
    weights = {"A": 250500, "B": 250500.5, "C": 250500.4}
    nets = [dict(id=k, geometry=BEAM, tested_with=n) for k, n in weights.items()]
    rows = dict(crs=CRS, net=nets, units={"net": {"tested_with": "g"}})
    data = dict(id=list(weights), geometry=[[(0, 0), (0.00009, 0)]] * 3, tested_with_g=list(weights.values()))
    # Net inherits a line, corner, age group and posts before tested_with.
    frame = bytearray([1])
    for key, grams in zip(weights, [250500, 250501, 250500], strict=True):
        frame += pack("<IcIqqqq", 1, key.encode(), 2, *BEAM[0], *BEAM[1])
        frame += pack("<BBBBd", 0, 0, 0, 2, grams)
    snapshot = packed(schema, folder / "nets.lox", frame)
    for supplied in (json.dumps(rows), snapshot, None):
        with ExitStack() as stack:
            if supplied is None:
                stack.enter_context(closing(open_map(schema, net=Table(data, crs=CRS))))
            run = core.Kept.capture(schema.layout, "", "", True, [], supplied)
            [bad] = json.loads(run.output(False)[1])["findings"]
            assert (bad["key"], bad["row"]) == ("schema.out_of_range/B@tested_with", 2)


def test_schema_change(tmp_path: Path) -> None:
    new = proposal(tmp_path / "new.toml", bounded("at_least = 0"))
    lox = Path(".venv/bin/lox")
    for old, after, code in [(PLAY, new, 1), (new, PLAY / "schema.toml", 0)]:
        result = subprocess.run([lox, "schema-change", old, after, "--json"], text=True, capture_output=True)
        assert result.returncode == code, result.stderr
        report = json.loads(result.stdout)
        assert "swing.seats" in str(report["data"])
        if old == PLAY:
            [rule] = report["rules"]
            assert (rule["id"], rule["status"]) == ("swing.room", "LOOK AT IT")
