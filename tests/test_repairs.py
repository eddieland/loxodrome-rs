"""Follow each repair on the same map, keeping unknown values unknown."""

import json
import subprocess
from contextlib import closing
from pathlib import Path
from struct import pack
from typing import Any

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map

LOX = Path(".venv/bin/lox").resolve()
PARK = Path("tests/park")
RULE = "rules/chute_steep.py"
CRS = "OGC:CRS84"


def park_map(tmp_path: Path, rule: str) -> Path:
    (tmp_path / "rules").mkdir()
    for path in ("schema.toml", rule, rule.removesuffix(".py") + ".toml"):
        (tmp_path / path).write_text((PARK / path).read_text().replace("from tests.park.", "from "))
    return tmp_path / "garden.json"


@pytest.fixture
def garden(tmp_path: Path) -> Path:
    return park_map(tmp_path, RULE)


def run(file: Path, *args: str, status: int = 0) -> str:
    done = subprocess.run([LOX, *args, "--map", file], cwd=file.parent, capture_output=True, text=True)
    assert done.returncode == status, done
    if status and "--json" not in args:
        assert file.name in done.stderr + done.stdout
    assert "panicked" not in done.stderr and "Traceback" not in done.stderr
    if status == 3:
        assert json.loads(done.stdout)["problems"][0]["fatal"]
    return done.stdout if "--json" in args else done.stderr + done.stdout


def repaired(file: Path, rows: dict[str, Any]) -> dict[str, Any]:
    file.write_text(json.dumps(rows))
    report = json.loads(run(file, "judge", "--json"))
    assert not report["findings"] and not report["stopped"] and not report["problems"]
    assert "wrong" not in json.loads(run(file, "try", RULE, "--json"))
    return dict(report)


def test_first_bad_number_is_the_first_row_to_fix(garden: Path) -> None:
    first = dict(id="A", geometry=[[0, 0], [10000, 0]], tested_with=250)
    rows = dict(crs=CRS, units={"net": {"tested_with": "kg"}}, net=[first, dict(first, id="B")])
    schema = Use(PARK).schema
    good = json.dumps(rows)
    bad = good.replace("250", "1e999", 1).replace("250", "NaN")
    for row, raw in [(1, bad), (2, bad.replace("1e999", "250"))]:
        garden.write_text(raw)
        hint = f"net row {row}"
        with pytest.raises(SchemaError, match=hint):
            Map.of_rows(schema, raw)
        for cmd, status in [(["judge"], 3), (["try", RULE], 1)]:
            message = run(garden, *cmd, status=status)
            assert hint in message and "finite" in message
    with closing(Map.of_rows(schema, good)) as on:
        assert not on.findings
    repaired(garden, rows)


def test_whole_heights_in_the_map_and_the_example(garden: Path) -> None:
    rule = garden.parent / RULE
    source = rule.read_text().replace(
        "_chute(meters(1.4), meters(0))", 'draw(Chute, "C", geometry=[[0, 0, 1400.0], [2, 0, 0.0]])'
    )
    source = source.replace('fails("C", 701,', 'fails("C", 701.0,')
    rule.write_text(source)
    reports = []
    for height in (2000, 2000.0):
        row = dict(id="E", geometry=[[0, 0, height * 0], [90000, 0, height]])
        report = repaired(garden, dict(crs=CRS, chute=[row]))
        assert report.pop("map_digest") == core.digest(garden.read_bytes())
        assert not report["gaps"]
        reports.append(report)
    assert reports[0] == reports[1]

    garden.write_text(json.dumps(dict(crs=CRS, chute=[dict(id="E", geometry=[[0, 0, 0], [90000, 0, 2000.5]])])))
    for cmd, status in [(["judge"], 4), (["try", RULE], 0)]:
        message = run(garden, *cmd, status=status)
        assert "whole millimetres" in message and "round" in message, message

    for bad in ("2000.5", "2000.0000001", "mm(2000.0000001)", "Length.of_base(2000000.0001)"):
        rule.write_text(source.replace("1400.0", bad))
        done = subprocess.run([LOX, "try", RULE], cwd=garden.parent, capture_output=True, text=True)
        why = done.stdout + done.stderr
        assert done.returncode and "vertex 0" in why and "whole millimetres" in why and "round" in why, why


@pytest.mark.parametrize("command", [["check", "."], ["try", RULE], ["compile", RULE], ["fuzz", RULE, "--cases", "1"]])
def test_fresh_example_refuses_a_fraction_before_building(garden: Path, command: list[str]) -> None:
    rule = garden.parent / RULE
    rule.write_text(
        rule.read_text().replace("_chute(meters(0), meters(2))", "_chute(meters(0), Length.of_base(2000000.25))")
    )
    done = subprocess.run([LOX, *command], cwd=garden.parent, capture_output=True, text=True)
    why = done.stdout + done.stderr
    assert done.returncode and "vertex 1" in why and "whole millimetres" in why and "round" in why, why
    assert not list(garden.parent.rglob("chute_steep*.wasm"))


def test_nan_in_a_height_keeps_its_place(garden: Path) -> None:
    chute = dict(id="C", geometry=[[0, 0, None], [10000, 0, 0]])
    rows = dict(crs=CRS, chute=[chute])
    garden.write_text(json.dumps(rows).replace("null", "NaN"))
    for cmd, status in [(["judge"], 3), (["try", RULE], 1)]:
        message = run(garden, *cmd, status=status)
        assert "chute row 1" in message and "null" in message and "height" in message
    assert [g["reason"] for g in repaired(garden, rows)["gaps"]] == ["missing_height"]


def test_remove_the_unit_from_a_boolean(garden: Path) -> None:
    rows = dict(crs=CRS, chute=[dict(id="C", geometry=[[0, 0, 0], [10000, 0, 0]], is_wet=True)])
    garden.write_text(json.dumps(dict(rows, units={"chute": {"is_wet": "m"}})))
    for cmd, status in [(["judge"], 4), (["try", RULE], 0)]:
        message = run(garden, *cmd, status=status)
        assert "chute row 1" in message and "Remove" in message and "units.chute.is_wet" in message
    assert not repaired(garden, rows)["gaps"]


def test_use_a_printable_ascii_id(garden: Path) -> None:
    post = dict(id="é", geometry=[0, 0])
    net = dict(id="N", geometry=[[0, 0], [10000, 0]], posts=["é"])
    garden.write_text(json.dumps(dict(crs=CRS, post=[post], net=[net])))
    for cmd, status in [(["judge"], 4), (["try", RULE], 0)]:
        message = run(garden, *cmd, status=status)
        assert "post row 1" in message and "1 to 64 printable ASCII" in message and "without spaces" in message
        assert "Update every link" in message
    new = "e" * 64
    repaired(garden, dict(crs=CRS, post=[dict(post, id=new)], net=[dict(net, posts=[new])]))


def test_try_distinguishes_an_omitted_map_from_an_empty_object(garden: Path) -> None:
    cmd = [str(LOX), "try", RULE]
    assert "--map FILE" in subprocess.check_output(cmd, cwd=garden.parent, text=True)
    garden.write_text("{}")
    message = run(garden, "try", RULE, status=1)
    assert "crs" in message and CRS in message and "--map FILE" not in message
    repaired(garden, {"crs": CRS})


def test_short_json_is_not_a_truncated_packed_file(garden: Path) -> None:
    garden.write_text('{"crs":"OGC:CRS84"}')
    message = run(garden, "judge", "--packed", status=3)
    assert "omit --packed" in message and "Finish writing" not in message
    assert not json.loads(run(garden, "judge", "--json"))["problems"]


def packed(garden: Path, latitude: int) -> bytes:
    layout = json.loads(core.print_schema("layout", str(garden.parent / "schema.toml")))
    kind = next(k["number"] for k in layout["kinds"] if k["name"] == "post")

    def frame(*posts: tuple[bytes, int]) -> bytes:
        data = bytes([kind]) + b"".join(pack("<IcIqqB", 1, name, 1, 0, lat, 0) for name, lat in posts)
        return pack("<I", len(data)) + data

    return (
        b"LOXROW1\n"
        + str(layout["digest"]).encode()
        + frame((b"A", 0), (b"B", 0))
        + frame((b"C", latitude))
        + pack("<I", 0)
    )


@pytest.mark.parametrize("latitude", [-(2**63), 91_000_000_000])
def test_packed_coordinates_name_the_row_across_frames(garden: Path, latitude: int) -> None:
    garden.write_bytes(packed(garden, latitude))
    message = run(garden, "judge", "--packed", status=3)
    assert "frame 2" in message and "post row 3" in message and "latitude" in message and "Rebuild" in message
    garden.write_bytes(packed(garden, 89_000_000_000))
    assert not json.loads(run(garden, "judge", "--packed", "--json"))["problems"]


@pytest.mark.parametrize("stale", [False, True])
def test_a_refused_packed_map_asks_for_the_right_format(garden: Path, stale: bool) -> None:
    data = packed(garden, 0)
    garden.write_bytes(data[:8] + b"0" * 16 + data[24:] if stale else data[:-6])
    args = ("judge", "--packed", "--json")
    [problem] = json.loads(run(garden, *args, status=3))["problems"]
    assert "LOXROW1" in problem["expected"]
    assert ("Rebuild" if stale else "Finish writing") in problem["text"]
    garden.write_bytes(data)
    assert not json.loads(run(garden, *args))["problems"]


@pytest.mark.parametrize("field", ["format", "words_of_core"])
def test_rebuild_the_stale_measurements_in_place(tmp_path: Path, field: str) -> None:
    schema = tmp_path / "schema.toml"
    schema.write_bytes((PARK / schema.name).read_bytes())
    output = tmp_path / "measures/park-measures.wasm"
    output.parent.mkdir()
    good = (PARK / "measures/park-measures.wasm").read_bytes()
    revision = f'"{field}":3'.encode()
    assert revision in good
    output.write_bytes(good.replace(revision, revision[:-1] + b"2"))
    with pytest.raises(ValueError, match=f"Rebuild.*{field}"):
        core.print_schema("layout", str(schema))
    # The measurement crate needs its kinds before it can build the replacement.
    core.print_schema("rust", str(schema))
    raw = Path("target/wasm32-unknown-unknown/rule/park_measures.wasm")
    command = ["cargo", "run", "-q", "--locked", "-p", "loxodrome-schema", "--", "measures"]
    subprocess.run([*command, schema, "measures/lib.rs", raw, output], check=True)
    assert output.read_bytes() == good
    assert json.loads(core.print_schema("layout", str(schema)))["measures"]["closest"]["edition"] == core.digest(good)


def test_map_diagnostics_name_the_source_and_the_repair(tmp_path: Path) -> None:
    rule = "rules/net_tested.py"
    file = park_map(tmp_path, rule)
    net = dict(id="N", geometry=[[0, 0], [10000, 0]], corner=None, age_group="all", posts=["P"], tested_with=250)
    post = dict(id="P", geometry=[0, 0])
    data = dict(crs=CRS, units={"net": {"tested_with": "kg"}}, net=[net], post=[post])
    missing = {k: v for k, v in net.items() if k != "tested_with"}
    good = json.dumps(data)
    two = json.dumps(dict(data, net=[dict(net, id="A"), net]))
    cases = [
        ("", 3, ["empty", "Supply"], good),
        (json.dumps(dict(data, net=[missing])), 0, ["net row 1", "tested_with", "known"], good),
        (good.replace("250", '"250"'), 4, ["net row 1", "tested_with", "quotes"], good),
        (good.replace("250", "NaN"), 3, ["net row 1", "NaN", "finite"], good),
        (json.dumps(dict(data, net=[dict(net, id="A", tested_with="250"), missing])), 4, ["net row 2", "known"], two),
        (
            json.dumps(dict(data, post=[post, post])),
            4,
            ["post row 1", "post row 2", "unique"],
            json.dumps(dict(data, post=[post, dict(post, id="Q")])),
        ),
        (good.replace('"kg"', '"m"'), 4, ["net row 1", "tested_with", "kg"], good),
        (good.replace('"net"', '"rope_net"'), 3, ["rope_net", "schema", "Convert"], good),
        (good.replace('"tested_with": 250', '"load_kg": 250'), 4, ["net row 1", "load_kg", "schema"], good),
        (good[: good.index("10000")], 3, ["net row 1", "writing"], good),
    ]
    for raw, status, clues, fixed in cases:
        file.write_text(raw)
        for args, code in [(("judge",), status), (("try", rule), int(status == 3))]:
            message = run(file, *args, status=code)
            assert file.name in message and all(word in message for word in clues), message
        file.write_text(fixed)
        report = json.loads(run(file, "judge", "--json", "--record-passes"))
        assert not report["gaps"] and not report["findings"] and not report["stopped"]
        assert "net.tested/N" in report["passed"]
        tried = json.loads(run(file, "try", rule, "--json"))
        assert tried["map"]["judged"] == len(json.loads(fixed)["net"])
        assert tried["map"]["findings"] == tried["map"]["no_verdict"] == 0


@pytest.mark.parametrize("text", ["[]", "true", "42", "null"])
def test_a_decoded_non_object_is_refused_like_its_json(text: str) -> None:
    schema = Use(PARK).schema
    for rows in (text, json.loads(text)):
        with pytest.raises(SchemaError, match="JSON object of tables"):
            Map.of_rows(schema, rows)
    with closing(Map.of_rows(schema, {"crs": CRS})) as on:
        with pytest.raises(SchemaError, match="JSON object of tables"):
            on.change(json.loads(text))
        on.change({"crs": CRS, "post": [{"id": "P", "geometry": [0, 0]}]})
        assert not on.findings


def test_a_nonfinite_flag_accepts_the_suggested_boolean(garden: Path) -> None:
    chute = dict(id="C", geometry=[[0, 0, 0], [10000, 0, 0]], is_wet=float("nan"))
    rows = dict(crs=CRS, chute=[chute])
    schema = Use(PARK).schema
    for raw in (rows, json.dumps(rows)):
        with pytest.raises(SchemaError, match=r"chute row 1.*is_wet.*true or false"):
            Map.of_rows(schema, raw)
    garden.write_text(json.dumps(rows))
    for args, status in [(["judge"], 3), (["try", RULE], 1)]:
        why = run(garden, *args, status=status)
        assert "true or false" in why and "finite number" not in why
    chute["is_wet"] = True
    with closing(Map.of_rows(schema, rows)) as on:
        assert not on.findings
    assert not repaired(garden, rows)["gaps"]


def test_a_table_withdrawal_before_the_bad_row_preserves_its_number() -> None:
    first = dict(id="A", geometry=[[0, 0], [10000, 0]])
    second = dict(id="B", geometry=[[0, float("nan")], [10000, 0]])
    edit = dict(crs=CRS, post=None, slide=[first, second])
    with closing(Map.of_rows(Use(PARK).schema, dict(crs=CRS, post=[]))) as on:
        with pytest.raises(SchemaError, match="slide row 2.*integer nanodegrees"):
            on.change(edit)
        second["geometry"] = [[0, 0], [10000, 0]]
        changed, _ = on.change(edit)
        assert len(changed) == 2 and not on.findings


def test_nested_height_precedes_a_bad_flag_in_a_python_mapping() -> None:
    schema = Use(PARK).schema
    point: list[float | None] = [0, 0, float("nan")]
    chute: dict[str, Any] = dict(id="C", geometry=[point, [10000, 0, 0]], is_wet=float("inf"))
    rows = dict(crs=CRS, chute=[chute])
    with pytest.raises(SchemaError, match=r"chute row 1.*geometry.*null") as first:
        Map.of_rows(schema, rows)
    assert "is_wet" not in str(first.value)
    point[2] = None
    with pytest.raises(SchemaError, match=r"chute row 1.*is_wet.*true or false"):
        Map.of_rows(schema, rows)
    chute["is_wet"] = False
    with closing(Map.of_rows(schema, rows)) as on:
        assert not on.findings


def test_advice_uses_the_declared_type_for_each_wrong_value(garden: Path) -> None:
    with (garden.parent / "schema.toml").open("a") as schema:
        schema.write("""
[kind.Kiosk]
about = "A park kiosk."
[kind.Kiosk.seats]
holds = "whole number"
about = "Seats by the counter."
[kind.Kiosk.gates]
holds = "whole number"
required = true
severity = "error"
about = "Gates in the railing."
[kind.Kiosk.ratio]
holds = "number"
about = "Share in shade."
[kind.Kiosk.load]
holds = "Weight"
unit = "kg"
about = "Load on the counter."
[kind.Kiosk.is_open]
holds = "yes or no"
about = "Open today."
[kind.Kiosk.label]
holds = "text"
about = "Name on the sign."
[kind.Kiosk.colour]
choice = ["red", "green"]
about = "Colour of the roof."
[kind.Kiosk.posts]
links = "Post"
about = "Supports."
[kind.Kiosk.marker]
link = "Post"
about = "Nearest sign."
""")
    # JSON links also allow a single target in place of a singleton list.
    wrong: dict[str, Any] = dict(whole=2, decimal=2.0, number=2.5, flag=True, text="2.5", array=[2], obj={"count": 2})
    cases: dict[str, tuple[str, Any, set[str]]] = {
        "seats": ("whole number", 2.0, {"whole", "decimal"}),
        "gates": ("whole number", 2.0, {"whole", "decimal"}),
        "ratio": ("finite number", 0.5, {"whole", "decimal", "number"}),
        "load": ("finite number", 1.5, {"whole", "decimal", "number"}),
        "is_open": ("true or false", True, {"flag"}),
        "label": ("text in double quotes", "Hill", {"text"}),
        "colour": ('"green"', "green", set()),
        "posts": ("list of", ["P"], set()),
        "marker": ("one existing", "P", set()),
    }
    rows: list[dict[str, Any]] = []
    fixes: list[dict[str, Any]] = []
    for field, (_, good, allowed) in cases.items():
        for kind, value in wrong.items():
            if kind not in allowed:
                row = {"id": f"K{len(rows)}", "gates": 1}
                rows.append({**row, field: value})
                fixes.append({**row, field: good})
    for bad in ("2.0", None, 2**53, -(2**53)):
        key = f"K{len(rows)}"
        rows.append({"id": key, "gates": bad})
        fixes.append({"id": key, "gates": 2})
    source = dict(crs=CRS, post=[dict(id="P", geometry=[0, 0])], units={"kiosk": {"load": "kg"}})
    garden.write_text(json.dumps(dict(source, kiosk=rows)))
    for args, status in [(["judge"], 4), (["try", RULE], 0)]:
        why = run(garden, *args, status=status)
        for i, (row, fixed) in enumerate(zip(rows, fixes, strict=True), 1):
            field = next(k for k in row if row[k] != fixed[k])
            clue = cases[field][0]
            assert any(f"kiosk row {i}, {field}." in line and clue in line for line in why.splitlines()), why
    repaired(garden, dict(source, kiosk=fixes))
    for field, (clue, good, _) in cases.items():
        hole: dict[str, Any] = dict(id="K", gates=1)
        hole[field] = float("nan")
        garden.write_text(json.dumps(dict(source, kiosk=[hole])))
        why = run(garden, "judge", status=3)
        assert clue in why and field in why and "kiosk row 1" in why, why
        hole[field] = good
        repaired(garden, dict(source, kiosk=[hole]))


def test_packed_unknown_weight_names_its_row_and_keeps_the_gap(tmp_path: Path) -> None:
    file = park_map(tmp_path, "rules/net_tested.py")
    layout = json.loads(core.print_schema("layout", str(file.parent / "schema.toml")))
    kinds = {k["name"]: k["number"] for k in layout["kinds"]}

    def frame(kind: str, row: bytes) -> bytes:
        return pack("<IB", 1 + len(row), kinds[kind]) + row

    def net(name: bytes, weight: bytes) -> bytes:
        plan = pack("<IcIqqqq", 1, name, 2, 0, 0, 10000, 0)
        # No corner, all ages, one link to P.
        values = pack("<BBI3sBIIc", 1, 2, 3, b"all", 2, 1, 1, b"P")
        return frame("net", plan + values + weight)

    data = b"LOXROW1\n" + layout["digest"].encode()
    data += net(b"A", pack("<Bd", 2, 250000.0))
    data += frame("post", pack("<IcIqqB", 1, b"P", 1, 0, 0, 0))
    end = pack("<I", 0)
    file.write_bytes(data + net(b"B", pack("<Bd", 2, float("nan"))) + end)
    why = run(file, "judge", "--packed", status=3)
    assert all(part in why for part in ("frame 3", "net row 2", '"B"', "tested_with", "tag 0", "unknown")), why
    file.write_bytes(data + net(b"B", b"\x00") + end)
    report = json.loads(run(file, "judge", "--packed", "--record-passes", "--json"))
    assert report["passed"] == ["net.tested/A"]
    assert [(g["subjects"], g["reason"]) for g in report["gaps"]] == [(["B"], "missing_value")]


def test_a_single_oversized_packed_row_can_use_json(tmp_path: Path) -> None:
    file = park_map(tmp_path, "rules/net_tested.py")
    layout = json.loads(core.print_schema("layout", str(file.parent / "schema.toml")))
    chute = next(k for k in layout["kinds"] if k["name"] == "chute")
    count = 360_000
    row = bytearray(pack("<BIcI", chute["number"], 1, b"C", count))
    for x in range(count):
        row.extend(pack("<qqq", x, 0, 0))
    row.extend(bytes(5))  # unknown corner, destination and three flags
    header = b"LOXROW1\n" + layout["digest"].encode()
    file.write_bytes(header + pack("<I", len(row)) + row + pack("<I", 0))
    why = run(file, "judge", "--packed", status=3)
    assert "one row" in why and "JSON" in why and "without --packed" in why
    points = ",".join(f"[{x},0,0]" for x in range(count))
    file.write_text('{"crs":"OGC:CRS84","chute":[{"id":"C","geometry":[' + points + "]}]}")
    report = json.loads(run(file, "judge", "--json"))
    assert not report["findings"] and not report["problems"] and not report["stopped"]
