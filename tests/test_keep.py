"""Portable judgements of invented parks, without reopening the source."""

import json
import subprocess
import sys
import zlib
from contextlib import ExitStack, closing
from pathlib import Path
from typing import Any, override

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.keep import open_run, replay
from loxodrome.rules.load import Use
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Covers, Judge, Map

PARK = Path("tests/park")
PLAY = Path("example/playground")
ROWS = Path("example/data/playground.json")
LOX = Path(sys.executable).with_name("lox")
CRS = "OGC:CRS84"


def invoke(*args: str | Path, cwd: Path | None = None, code: int = 0) -> str:
    done = subprocess.run([LOX, *args], capture_output=True, text=True, cwd=cwd)
    assert done.returncode == code, (done.stdout, done.stderr)
    if code == 2:
        assert "Traceback" not in done.stderr
        return done.stderr
    return done.stdout


def test_command_is_repeatable_and_matches_judge(tmp_path: Path) -> None:
    file = tmp_path / "park.lox"
    args = ["judge", str(PLAY), "--map", str(ROWS), "--record-passes"]
    original = invoke(*args, code=4)
    assert invoke(*args, "--keep", file, code=4) == original
    second = tmp_path / "second"
    assert invoke(*args, "--keep", second, code=4) == original
    assert second.read_bytes() == file.read_bytes()
    invoke("report", second.name, cwd=tmp_path, code=4)
    assert replay(file) == json.loads(original)
    line = invoke("replay", file.name, cwd=tmp_path)
    assert "Same answer" in line and "Same engine" in line and len(line.splitlines()) == 1


def test_a_finding_without_a_pin_survives_new_settings_and_a_kept_run(tmp_path: Path) -> None:
    park = Use(PARK, only=PARK / "rules/permit_signed.py")
    file = tmp_path / "permit.lox"
    with (
        closing(Map.of_rows(park.schema, (PARK / "permits.json").read_text())) as on,
        closing(Judge(park.schema, park.rule("permit.signed"))) as judge,
    ):
        judge.lay(file='severity="error"\nmax_unsigned=1\nwhy="Allow one"')
        judge.remember()
        assert judge.all(record_passes=True).passed == ["permit.signed/P", "permit.signed/S"]
        judge.lay()
        answer = judge.all(record_passes=True)
        [finding] = answer.findings
        assert finding["key"] == "permit.signed/P" and finding["subjects"] == ["P"]
        assert finding["measured"] == 1 and finding["at"] is None and finding["no_place"] is True
        assert answer.passed == ["permit.signed/S"]
        assert [g["key"] for g in answer.gaps] == ["permit.signed/U"]
        report = on.keep(file, [judge], record_passes=True)
    assert report["findings"] == [finding]
    assert replay(file) == report


def test_replay_the_strip_kept_by_0_1_0(tmp_path: Path) -> None:
    # Frozen at v0.1.0 (9811564) with tests/park/strip.json, post.strip and
    # the park measurements. The measurement used line_add for its own ring.
    file = Path(__file__).with_name("post-strip-0.1.0.lox").resolve()
    [finding] = json.loads(open_run(file).output(False)[1])["findings"]
    assert finding["key"] == "post.strip/P" and "constructed" not in finding
    # Releases up to 0.2.0 called their engine 0.0.1.
    line = invoke("replay", file, cwd=tmp_path)
    assert "Same answer. Different engine (saved 0.0.1, now " in line
    invoke("report", file, "--out", "strip.html", cwd=tmp_path, code=4)
    assert (tmp_path / "strip.html").is_file()
    [answer] = json.loads(invoke("explain", "post.strip/P", file, "--json", cwd=tmp_path))["occurrences"]
    assert not any(r["op"] in ("line_add", "line_extend") for r in answer["reads"])
    [walk] = [r for r in answer["reads"] if r["op"] == "own_crossings"]
    assert len(walk["points"]) == 6


def test_explain_the_strip_matches_0_1_0_bytes() -> None:
    # The released CLI wrote the fixture with this relative path in "map".
    file = Path("tests/post-strip-0.1.0.lox")
    actual = subprocess.check_output([LOX, "explain", "post.strip/P", file, "--json"])
    assert actual == file.with_suffix(".explain.json").read_bytes()


def test_replay_the_survey_kept_by_0_1_0(tmp_path: Path) -> None:
    # At 9811564 a Rust WithSurvey wrapper read the mean height of
    # AnyLine::through([a.end(), b.start()]). B lacks its first sample.
    file = Path(__file__).with_name("chute-join-0.1.0.lox").resolve()
    [gap] = json.loads(open_run(file).output(False)[1])["gaps"]
    assert (gap["key"], gap["reason"], gap["about"]) == ("chute.join/A", "missing_height", "A")
    assert "Same answer" in invoke("replay", file, cwd=tmp_path)
    invoke("report", file, "--out", "join.html", cwd=tmp_path)
    assert (tmp_path / "join.html").is_file()


def test_replay_fractional_micrometres_kept_by_0_1_0(tmp_path: Path) -> None:
    # Kept with lox judge at 9811564. The last sample of "Up is as steep
    # as down" was Length.of_base(2000000.25), rounded to 2000 mm.
    file = Path(__file__).with_name("chute-height-0.1.0.lox").resolve()
    run = open_run(file)
    [module] = run.modules
    example = json.loads(core.rule_section(module))["examples"][3]
    height = example["things"][0]["values"]["geometry"][1][2]
    assert height == {"count": 2000000.25, "unit": "um", "of": "Length"}
    [finding] = json.loads(run.output(False)[1])["findings"]
    assert (finding["key"], finding["measured"]) == ("chute.steep/C", 1797)
    assert "Same answer" in invoke("replay", file, cwd=tmp_path)


def test_replay_explains_a_whole_height_that_used_to_leave_a_gap(tmp_path: Path) -> None:
    # Kept by 0.1.0 (9811564) with a raw height and no_verdict("C", "schema").
    file = Path(__file__).with_name("chute-gap-0.1.0.lox").resolve()
    run = open_run(file)
    assert not json.loads(run.output(False)[1])["stopped"]
    [module] = run.modules
    example = json.loads(core.rule_section(module))["examples"][3]
    height = example["things"][0]["values"]["geometry"][1][2]
    assert type(height) is float and height == 2000.0
    assert example["expect"] == [{"on": "C", "reason": "schema"}]

    line = invoke("replay", file, cwd=tmp_path, code=1)
    assert len(line.splitlines()) == 1
    assert "Different answer" in line and "stopped" in line
    assert "Decimal summit" in line and "2000.0 mm" in line
    assert "schema gap" in line and "valid" in line and "Update" in line
    [stop] = replay(file)["stopped"]
    assert "Decimal summit" in stop["why"] and "2000.0 mm" in stop["why"]


def test_repeated_names_cannot_change_a_kept_judgement(tmp_path: Path) -> None:
    file = tmp_path / "park.lox"
    invoke("judge", PLAY, "--map", ROWS, "--keep", file, code=4)
    run = open_run(file)
    assert run.snapshot is not None
    saved = json.loads(run.snapshot)
    saved["table_columns"] = {"swing": ["seats", "seats"]}
    with pytest.raises(ValueError, match="seats.*once"):
        run.explain("swing.room", "swing.room/by-the-oak", json.dumps(saved))


class _Repeated(dict[str, Any]):
    """Like a MultiDict, with the first value visible by key."""

    def __init__(self, key: str, first: Any, second: Any) -> None:
        super().__init__({key: first})
        self.pairs = [(key, first), (key, second)]

    @override
    def items(self) -> Any:
        return iter(self.pairs)


class _First(_Repeated):
    @override
    def items(self) -> Any:
        return dict.items(self)

    def getlist(self, key: str) -> list[Any]:
        return [value for name, value in self.pairs if name == key]


@pytest.mark.parametrize("mapping", [_Repeated, _First])
def test_repeated_rule_settings_in_a_mapping(mapping: type[_Repeated]) -> None:
    layout = Use(PARK).schema.layout
    with pytest.raises(ValueError, match=r"net\.tested.*once"):
        Pieces(layout, [], files=mapping("net.tested", "min_weight_kg = 200", "min_weight_kg = 300"))
    with pytest.raises(ValueError, match=r"net\.tested.*once"):
        Pieces(layout, [], times=mapping("net.tested", 1, 2))


def test_repeated_owner_cannot_hide_an_invalid_cell(tmp_path: Path) -> None:
    file = tmp_path / "park.lox"
    invoke("judge", PLAY, "--map", ROWS, "--keep", file, code=4)
    run = open_run(file)
    pieces = core.Pieces(run.schema, run.modules, "", "[{},{},false]")
    with pytest.raises(ValueError, match="by-the-oak.*once"):
        pieces.cut(ROWS.read_text(), [[], []], 4096, '{"by-the-oak":[9,9],"by-the-oak":[0,0]}')
    for mapping in (_Repeated, _First):
        with pytest.raises(ValueError, match="by-the-oak.*once"):
            Pieces(run.schema, run.modules).cut(
                ROWS.read_text(), [[], []], owners=mapping("by-the-oak", [0, 0], [9, 9])
            )


def test_keep_cannot_overwrite_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "guarded"
    folder.mkdir()
    schema = folder / "schema.toml"
    original = (PLAY / "schema.toml").read_bytes()
    schema.write_bytes(original)
    with monkeypatch.context() as local:
        local.chdir(tmp_path)
        with closing(Map.of_rows(Use(folder).schema, {"crs": CRS})) as on:
            with pytest.raises(SchemaError, match="separate"):
                on.keep(schema, [])
    assert schema.read_bytes() == original
    rows = tmp_path / "data.json"
    rows.write_bytes(ROWS.read_bytes())
    assert "separate" in invoke("judge", PLAY, "--map", rows, "--keep", rows, code=2)
    assert rows.read_bytes() == ROWS.read_bytes()


@pytest.mark.parametrize("raw", ["{", '{"crs":"OGC:CRS84","covers":{"shell":[]}}'])
def test_refusal(tmp_path: Path, raw: str) -> None:
    (tmp_path / "bad.json").write_bytes(raw.encode())
    file = tmp_path / "bad.lox"
    original = invoke("judge", PLAY, "--map", tmp_path / "bad.json", "--keep", file, "--record-passes", code=3)
    assert replay(file) == json.loads(original)
    assert json.loads(original)["problems"][0]["fatal"]
    assert "Same answer" in invoke("replay", file, cwd=tmp_path)


def test_kept_fractional_height_matches_the_010_snapshot(tmp_path: Path) -> None:
    rows = dict(crs=CRS, chute=[dict(id="E", geometry=[[0, 0, 0], [90000, 0, 2000.5]])])
    file = tmp_path / "height.lox"
    with closing(Map.of_rows(Use(PARK).schema, rows)) as on:
        report = on.keep(file, [])
    [finding] = report["findings"]
    assert finding["detail"] == "vertex 1 has an invalid height in mm"
    # v0.1.0 with the Python host's serde_json/preserve_order feature.
    assert report["map_digest"] == "64066cdfd286629b"
    assert replay(file) == report


def test_judges_select_the_open_edited_map(tmp_path: Path) -> None:
    park = Use(PARK, only=PARK / "rules/post_room.py")
    rows = json.loads((PARK / "three.json").read_bytes())
    file = tmp_path / "park.lox"
    with closing(Map.of_rows(park.schema, rows)) as on, closing(Judge(park.schema, park.rule("post.room"))) as judge:
        judge.lay(profile=(PARK / "room.toml").read_text())
        on.change({"crs": CRS, "net": []})
        expected = judge.all(record_passes=True)
        with closing(Map(park.schema)):
            report = on.keep(file, [judge], record_passes=True)
            assert core.selected() == on.number
        assert report["findings"] == expected.findings and expected.findings
        assert report["passed"] == expected.passed
    assert replay(file) == report


def test_table_replay_preserves_a_missing_required_link(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from loxodrome.ext.tables import Table, open_map

    from tests import undrawn_walk

    folder = Path("saved_walks")
    undrawn_walk.pace(tmp_path / folder)
    monkeypatch.chdir(tmp_path)
    park = Use(folder)
    walks = Table({"id": [7], "pace": [100]}, prefix="W/")
    with pytest.raises(SchemaError, match="at least one written id"):
        open_map(park.schema, walk=walks)

    file = tmp_path / "walk.lox"
    with (
        closing(open_map(park.schema, recover=True, walk=walks)) as on,
        closing(Judge(park.schema, park.rule("walk.pace"))) as judge,
    ):
        saved = on.keep(file, [judge], record_passes=True)
    assert replay(file) == saved
    assert not saved["stopped"] and not saved["passed"]
    [issue], [gap] = saved["findings"], saved["gaps"]
    assert issue["row"] == 1 and issue["found"] is None
    assert issue["key"] == gap["cause"] == "schema.required_link/W%2F7@kerb"
    assert gap["key"] == "walk.pace/W%2F7" and gap["reason"] == "schema"
    assert gap["subjects"] == issue["subjects"] == ["W/7"]
    assert gap["sources"] == issue["sources"] == [{"kind": "walk", "id": 7}]


@pytest.mark.parametrize("recover", [False, True])
def test_incoming_follows_supplied_parquet_rows_and_survives_replay(tmp_path: Path, recover: bool) -> None:
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    shape = pytest.importorskip("shapely")
    from loxodrome.ext.tables import Table, open_map

    park = Use(PARK, only=PARK / "rules/post_entries.py")
    posts = Table({"id": ["P"], "geometry": [(0, 0)]}, crs=CRS)
    nets = Table({"id": [], "geometry": []}, crs=CRS)
    lines = [shape.LineString([(x, 0), (x, 0.001)]).wkb for x in (0.001, 0.002)]
    column = {"encoding": "WKB", "geometry_types": ["LineString"]}
    geo = {"version": "1.1.0", "primary_column": "geometry", "columns": {"geometry": column}}
    slides = pa.table(
        {"id": ["Z", "A"], "geometry": lines, "posts": [["P", "P"], ["P"]]}, metadata={"geo": json.dumps(geo)}
    )
    path = tmp_path / "slides.parquet"
    pq.write_table(slides, path, row_group_size=1)
    file = tmp_path / "run.lox"
    for groups, pin in [([0, 1], 1000000), ([1, 0], 2000000)]:
        rows = pq.ParquetFile(path).read_row_groups(groups)
        with (
            closing(open_map(park.schema, recover=recover, post=posts, slide=Table(rows, crs=CRS), net=nets)) as on,
            closing(Judge(on.schema, park.rule("post.entries"))) as judge,
        ):
            [finding] = judge.all().findings
            assert (finding["measured"], finding["at"]["lon_ndeg"]) == (3, pin)
            saved = on.keep(file, [judge])
            assert saved["findings"] == [finding]
        assert replay(file) == saved


def test_tables_with_a_window_rejected_occurrences_and_measurements(tmp_path: Path) -> None:
    pa = pytest.importorskip("pyarrow")
    shape = pytest.importorskip("shapely")
    from loxodrome.ext.tables import Table, kept_to_arrow, open_map

    park = Use(PARK)
    point = shape.Point(120.1234567894, 4.0)
    posts = pa.table({"id": [7, 8, 8], "geometry": [point.wkb] * 3, "age_group": [None, "all", "all"]})
    line = shape.LineString([(120, 4, 2.0004), (120.00001, 4, 0)])
    slides = Table(
        {"id": ["05"], "geometry": [shape.LineString([(120, 4), (120.00001, 4)])], "posts": [[7, 7, 8]]},
        prefix="S:",
        crs=CRS,
    )
    chutes = Table({"id": [10**25], "geometry": [line]}, z="m", prefix="C:", crs=CRS)
    shell = [[-200000, -200000], [200000, -200000], [200000, 200000], [-200000, 200000]]
    covers: Covers = {"shell": shell, "kinds": {"slide": "world"}, "incoming_m": {"frame.posts": 3}}
    file = tmp_path / "table.lox"
    with ExitStack() as stack:
        on = stack.enter_context(
            closing(
                open_map(
                    park.schema,
                    recover=True,
                    covers=covers,
                    chute=chutes,
                    slide=slides,
                    post=Table(posts, prefix="P:", crs=CRS, nulls={"age_group": "none"}),
                )
            )
        )
        judges = [
            stack.enter_context(closing(Judge(on.schema, park.rule(rule))))
            for rule in ["post.room", "frame.posts", "chute.steep", "chute.drops"]
        ]
        saved = on.keep(file, judges, record_passes=True)
        assert not saved["stopped"]
        assert len([f for f in saved["findings"] if f["rule"] == "schema.duplicate_id"]) == 2
        assert any(f["sources"][0]["id"] == 10**25 for f in saved["findings"])
        assert any(f["sources"][0]["id"] == "05" for f in saved["findings"])
    assert replay(file) == saved
    data = json.loads(open_run(file).snapshot or "")
    exported = kept_to_arrow(file)
    assert exported["chute"]["@source"].to_pylist() == [{"prefix": "C:", "id": str(10**25), "integer": True}]
    assert exported["slide"]["@source"].to_pylist() == [{"prefix": "S:", "id": "05", "integer": False}]
    assert data["covers"] == covers
    assert data["rows"]["post"] == [{"id": "P:7", "geometry": [120123456789, 4000000000], "age_group": None}]
    assert data["rows"]["slide"][0]["posts"] == ["P:7", "P:7", "P:8"]
    assert data["rows"]["chute"][0]["geometry"][0][2] is None
    [height] = [f for f in saved["findings"] if f["rule"] == "schema.height"]
    assert height["detail"] == "vertex 0 has an invalid height in mm"
    assert "net" not in data["rows"]


def test_fuzzer_reports_byte_for_byte(tmp_path: Path) -> None:
    park = Use(PARK, only=PARK / "rules/post_room.py")
    with (
        closing(Map.of_rows(park.schema, {"crs": CRS})) as on,
        closing(Judge(park.schema, park.rule("post.room"))) as judge,
    ):
        file = tmp_path / "sample.lox"
        on.keep(file, [judge])
    saved = open_run(file)
    rule, *measures = saved.modules
    fuzzer = core.Fuzzer(saved.schema, [rule], measures, {})
    modules: list[tuple[str, bytes, str | None, str]] = [("room", rule, None, "")]
    modules.extend(("measure", m, None, "") for m in measures)
    for index in range(16):
        raw = fuzzer.map(180, index, index % 2 == 0)
        run = core.Kept.capture(saved.schema, "", "", True, modules, raw)
        header, body = run.pack()
        file.write_bytes(header.encode() + b"\n" + zlib.compress(body))
        again = open_run(file)
        same, _, fresh = again.replay()
        start = 0
        for part in json.loads(header)["parts"]:
            if part["name"] == "report":
                assert same and fresh.encode() == body[start : start + part["bytes"]], raw
                break
            start += part["bytes"]
        else:
            pytest.fail("missing report")
        assert not json.loads(fresh)["stopped"]


def test_hostile_files_and_changed_answers(tmp_path: Path) -> None:
    file = tmp_path / "input.lox"
    invoke("judge", PLAY, "--map", ROWS, "--keep", file, "--record-passes", code=4)
    original = file.read_bytes()
    line, stream = original.split(b"\n", 1)
    body = zlib.decompress(stream)
    manifest: dict[str, Any] = json.loads(line)
    bad = tmp_path / "bad.lox"

    def damaged(header: dict[str, Any], content: bytes = stream) -> bytes:
        return json.dumps(header).encode() + b"\n" + content

    for value in (
        b"",
        b"abc",
        b"x" * 65537,
        original[:-1],
        original + b"!",
        original + stream,
        damaged(manifest, zlib.compress(b"0" * 2000000)),
        damaged(manifest, zlib.compress(body[::-1])),
    ):
        bad.write_bytes(value)
        with pytest.raises(SchemaError):
            replay(bad)
    assert "digest" in invoke("replay", bad, code=2)
    for name in ("../map", "/map", "schema", "map\x00"):
        header = json.loads(line)
        header["parts"][1]["name"] = name
        bad.write_bytes(damaged(header))
        assert "Expected map" in invoke("replay", bad, code=2)
    bad.write_bytes(damaged(dict(manifest, format=2)))
    assert "format 2" in invoke("replay", bad, code=2)
    bad.write_bytes(damaged(dict(manifest, engine="old")))
    assert "Different engine" in invoke("replay", bad)
    # A valid file whose stored answer has changed. Digest agreement alone cannot establish replay.
    start = 0
    for part in manifest["parts"]:
        end = start + part["bytes"]
        if part["name"] == "report":
            answer = body[start:end].replace(b"swing.room/by-the-oak", b"swing.room/by-the-elm")
            part["digest"] = core.digest(answer)
            body = body[:start] + answer + body[end:]
        start = end
    bad.write_bytes(damaged(dict(manifest, engine="old"), zlib.compress(body)))
    result = invoke("replay", bad, code=1)
    assert "Different engine" in result and len(result.splitlines()) == 1
    assert "swing.room/by-the-elm" in result and "swing.room/by-the-oak" in result


def test_inspect_without_source_or_loader(tmp_path: Path) -> None:
    file = tmp_path / "visit.lox"
    local = tmp_path / "local.toml"
    local.write_text('["swing.room"]\nversion = 1\nmin_room_mm = 1400\nwhy = "More space."\n')
    invoke("judge", PLAY, "--map", ROWS, "--profile", local, "--keep", file, code=4)
    local.unlink()
    invoke("report", file.name, cwd=tmp_path, code=4)
    page = (tmp_path / "report.html").read_text()
    assert "by-the-gate" in page and "Seats of a swing" in page
    key = "swing.room/by-the-gate"
    result = json.loads(invoke("explain", key, file.name, "--json", "--html", "key.html", cwd=tmp_path))
    assert result["status"] == "finding"
    assert key in (tmp_path / "key.html").read_text()
    assert "1400 mm" in invoke("explain", key, "--report", file.name, cwd=tmp_path)
    assert "separate" in invoke("report", file.name, "--out", file.name, cwd=tmp_path, code=2)
    assert "separate" in invoke("explain", key, file.name, "--html", file.name, cwd=tmp_path, code=2)
    assert "Same answer" in invoke("replay", file, cwd=tmp_path)
    assert not (tmp_path / "target").exists()


def test_cut_and_rejected_rows_do_not_renumber_the_survey(tmp_path: Path) -> None:
    park = Use(PARK, only=PARK / "rules/post_pair.py")
    shell = [[-200000, -200000], [200000, -200000], [200000, 200000], [-200000, 200000]]
    rows = {
        "crs": CRS,
        "covers": {"shell": shell},
        "post": [
            {"id": "bad", "geometry": [-180000, 0], "age_group": "other"},
            {"id": "edge", "geometry": [199999, 0]},
        ],
    }
    file = tmp_path / "window.lox"
    with closing(Map.of_rows(park.schema, rows)) as on, closing(Judge(park.schema, park.rule("post.pair"))) as judge:
        original = on.keep(file, [judge], record_passes=True)
    assert original == replay(file)
    assert any(g["reason"] == "outside_coverage" for g in original["gaps"])
    result = json.loads(invoke("explain", "post.pair/edge", file, "--json", cwd=tmp_path))
    [occurrence] = result["occurrences"]
    corner = occurrence["window"][0]
    assert corner["lon_ndeg"] == corner["lat_ndeg"] == -200000
    assert occurrence["things"][0]["row"] == 2
    problem = json.loads(invoke("explain", original["findings"][0]["key"], file, "--json", cwd=tmp_path))
    assert problem["problem"]["row"] == 1
    invoke("report", "--report", file, cwd=tmp_path, code=4)
    assert '"edge":{"kind":"post","points":[[199999,0]],"row":2' in (tmp_path / "report.html").read_text()


def test_arrow_export_keeps_null_meanings_and_whole_vertices(tmp_path: Path) -> None:
    pa = pytest.importorskip("pyarrow")
    from loxodrome.ext.tables import kept_to_arrow

    park = Use(PARK, only=PARK / "rules/post_pair.py")
    rows = {
        "crs": CRS,
        "post": [
            {"id": "none", "geometry": [0, 0], "age_group": None},
            {"id": "unknown", "geometry": [0, 1]},
            {"id": "bad", "geometry": []},
        ],
        "net": [],
        "chute": [{"id": "C", "geometry": [[120000000001, 0, None], [120000000002, 0, 0], [120000000003, 0, None]]}],
    }
    file = tmp_path / "columns.lox"
    with closing(Map.of_rows(park.schema, rows)) as on:
        on.keep(file, [])
    tables = kept_to_arrow(file)
    assert set(tables) == {"post", "net", "chute"}
    assert tables["net"].num_rows == 0
    posts = tables["post"]
    assert posts["age_group"].to_pylist() == [None, None]
    assert ["age_group" in known for known in posts["@known"].to_pylist()] == [True, False]
    assert json.loads(posts.schema.metadata[b"loxodrome"])["omitted"][0]["finding"]["row"] == 3
    vertices = tables["chute"]["geometry"]
    assert vertices.type.value_type.value_type == pa.int64()
    assert vertices.to_pylist() == [[[120000000001, 0, None], [120000000002, 0, 0], [120000000003, 0, None]]]


def test_strict_tables_keep_the_supplied_columns_and_source_ids(tmp_path: Path) -> None:
    pa = pytest.importorskip("pyarrow")
    shape = pytest.importorskip("shapely")
    from loxodrome.ext.tables import Table, kept_to_arrow, open_map

    park = Use(PARK, only=PARK / "rules/frame_posts.py")
    point = shape.Point(-101.123456789, 0.005)
    path = shape.LineString([point, shape.Point(-101.1234, 0.005)])
    posts = Table(pa.table({"id": [-7], "geometry": [point.wkb]}), prefix="P:", crs=CRS)
    frames = Table(
        {"id": [5], "geometry": [path], "posts": [[-7, -7, -7]], "age_group": [None]},
        prefix="S:",
        crs=CRS,
        nulls={"age_group": "unknown"},
    )
    chute = Table({"id": ["05"], "geometry": [shape.LineString([(0, 0, -1.123), (0.00001, 0, 0)])]}, crs=CRS, z="m")
    file = tmp_path / "strict.lox"
    with (
        closing(open_map(park.schema, slide=frames, post=posts, chute=chute)) as on,
        closing(Judge(on.schema, park.rule("frame.posts"))) as judge,
    ):
        expected = judge.all(record_passes=True)
        result = on.keep(file, [judge], record_passes=True)
        assert result["findings"] == expected.findings
        assert result["findings"][0]["sources"] == [{"kind": "slide", "id": 5}]
        again = tmp_path / "again.lox"
        on.keep(again, [judge], record_passes=True)
        assert again.read_bytes() == file.read_bytes()
    assert replay(file) == result
    tables = kept_to_arrow(file)
    assert "age_group" not in tables["post"].column_names
    assert tables["slide"]["age_group"].to_pylist() == [None]
    assert "age_group" not in tables["slide"]["@known"][0].as_py()
    assert tables["post"]["geometry"].to_pylist() == [[-101123456789, 5000000]]
    assert tables["chute"]["geometry"].to_pylist() == [[[0, 0, -1123000], [10000, 0, 0]]]
    assert tables["slide"]["posts"].to_pylist() == [["P:-7"] * 3]


def test_keep_packed_and_replay_on_other_workers(tmp_path: Path) -> None:
    """Two active workers, including a trial. Only the archive travels."""
    from struct import pack

    def string(text: str) -> bytes:
        return pack("<I", len(text)) + text.encode("ascii")

    layout = json.loads(Use(PLAY).schema.layout)
    block = bytearray([0])
    for swing in json.loads(ROWS.read_bytes())["swing"]:
        block += string(swing["id"])
        block += pack("<I", len(swing["geometry"]))
        for x, y in swing["geometry"]:
            block += pack("<qq", x, y)
        block += pack("<Bd", 2, swing["seats"]) if "seats" in swing else b"\0"
        block += b"\2" + string(swing["age_group"])
    packed = tmp_path / "map.lox"
    packed.write_bytes(b"LOXROW1\n" + layout["digest"].encode() + pack("<I", len(block)) + block + pack("<I", 0))

    folder = tmp_path / "rules"
    folder.mkdir()
    (folder / "__init__.py").touch()
    for name in ("schema.toml", "words.py", "rules/swing_room.py", "rules/swing_room.toml"):
        (tmp_path / name).write_text((PLAY / name).read_text().replace("from example.playground.", "from "))
    (folder / "other.py").write_text((folder / "swing_room.py").read_text().replace("swing.room", "swing.other"))
    (folder / "other.toml").write_text("trial = true\n" + (folder / "swing_room.toml").read_text())
    kept = tmp_path / "run.lox"
    serial = tmp_path / "serial.lox"
    args = ["judge", "--map", packed.name, "--packed", "--record-passes"]
    original = invoke(*args, "--keep", serial, cwd=tmp_path, code=4)
    assert invoke(*args, "--jobs", "2", "--keep", kept, cwd=tmp_path, code=4) == original
    assert kept.read_bytes() == serial.read_bytes()
    assert invoke(*args, "--jobs", "2", "--spill", tmp_path, cwd=tmp_path, code=4) == original
    result = json.loads(original)
    assert result["map_digest"] == core.digest(packed.read_bytes())
    assert result["findings"] and result["gaps"] and result["passed"] and result["tried"]["findings"]
    ordinary = invoke("judge", "--map", ROWS.resolve(), "--record-passes", cwd=tmp_path, code=4)
    assert result == {**json.loads(ordinary), "map_digest": result["map_digest"]}

    assert "packed map" in invoke("replay", packed, code=2)
    packed.unlink()
    empty = tmp_path / "empty"
    empty.mkdir()
    for jobs in ("1", "2", "auto"):
        assert "Same answer" in invoke("replay", kept, "--jobs", jobs, cwd=empty)
    assert replay(kept) == result
    assert not list(empty.iterdir())


def test_keep_and_replay_refuse_spill_before_writing(tmp_path: Path) -> None:
    kept = tmp_path / "run.lox"
    invoke("judge", PLAY, "--map", ROWS, "--keep", kept, code=4)
    original = kept.read_bytes()
    args: list[str | Path] = ["judge", PLAY, "--map", ROWS, "--jobs", "2", "--keep", kept]
    assert "Omit --spill" in invoke(*args, "--spill", tmp_path, code=2)
    assert "Omit --spill" in invoke("replay", kept, "--jobs", "2", "--spill", tmp_path, code=2)
    assert "saved map" in invoke("replay", kept, "--packed", code=2)
    assert "--jobs needs" in invoke("replay", kept, "--jobs", "0", code=2)
    assert kept.read_bytes() == original
    assert not list(tmp_path.glob("*.part"))


def test_a_refused_binary_input_cannot_replace_a_kept_run(tmp_path: Path) -> None:
    packed = tmp_path / "bad.lox"
    packed.write_bytes(b"LOXROW1\n\xff")
    kept = tmp_path / "run.lox"
    kept.write_bytes(b"unchanged")
    message = invoke("judge", PLAY, "--map", packed, "--packed", "--keep", kept, code=2)
    assert "Cannot keep a refused packed map" in message
    assert kept.read_bytes() == b"unchanged"


def test_explain_each_emission_with_one_shared_search_gap(tmp_path: Path) -> None:
    (tmp_path / "schema.toml").write_bytes(Path("tests/survey/schema.toml").read_bytes())
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "shared.toml").write_text('severity="error"\nmax_nearby=0\nwhy="Keep some room."')
    (rules / "shared.py").write_text('''from kinds import Bench
from loxodrome.rules import AtMost, Example, Measured, draw, emit, fails, meters, near, rule

@rule("bench.shared", version=1, limit=AtMost("max_nearby"), reach=meters(1))
def shared(bench: Bench) -> Measured:
    """Leave the earlier seats clear."""
    found = near(Bench, bench, meters(1))
    for other in found:
        emit(other, Measured(1 if other.precedes(bench) else 0))
    return Measured.nothing()

P = draw(Bench, "P", [(0, 0)])
EXAMPLES = [
    Example("Alone", [P]),
    Example("Two seats", [P, draw(Bench, "T", [(0, 0)])], fails("T@P", 1, at=(0, 0))),
]
''')
    benches = [dict(id=name, geometry=[0, 0]) for name in ("P", "T", "U")]
    (tmp_path / "rows.json").write_text(json.dumps(dict(crs=CRS, bench=[*benches, {"id": "Z"}])))
    fresh = [".", "--map", "rows.json"]
    saved = json.loads(invoke("judge", *fresh, "--keep", "run.lox", "--record-passes", cwd=tmp_path, code=4))
    [gap] = [g for g in saved["gaps"] if g["key"] == "bench.shared/P"]
    assert gap["about"] == "Z" and not saved["passed"]
    for source in (fresh, ["run.lox"]):
        for suffix in ("", "@T", "@U"):
            result = json.loads(invoke("explain", "bench.shared/P" + suffix, *source, "--json", cwd=tmp_path))
            [answer] = result["occurrences"]
            assert result["status"] == "gap" and answer["gap"] == gap
            assert answer["missing"]["id"] == "Z"
