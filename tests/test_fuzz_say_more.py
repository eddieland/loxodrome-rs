"""Exercise format 3 with generated rows and real compiled judgements."""

import json
import random
import shutil
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.maps import Layout
from loxodrome.rules.load import schema_at

from tests.test_fuzz import PARK, fuzz

Rows = dict[str, Any]


def sample(engine: core.Fuzzer, index: int, faulty: bool = False) -> tuple[Rows, Rows]:
    raw = engine.map(1, index, faulty)
    said = json.loads(engine.run(raw, "whole", "", [[], []]))
    assert not said.get("stopped") and bool(said["invalid"]) == faulty
    return json.loads(raw), said


def test_required_kerbs_survive_generation_and_shrinking() -> None:
    engine = fuzz(PARK / "rules/walk_pace.py")
    layout = Layout(json.loads(schema_at(PARK).layout), json.loads(engine.sections()))

    def linked(rows: Rows) -> None:
        ids = {k["id"] for k in rows["kerb"]}
        for walk in rows["walk"]:
            assert walk["kerb"] and set(walk["kerb"]) <= ids

    for i in range(64):
        rows, _ = sample(engine, i)
        assert rows["walk"]
        linked(rows)
        if i < 8:
            for smaller in layout.smaller(rows):
                linked(smaller)
    sample(engine, 0, faulty=True)


def test_required_links_form_a_cycle_even_when_the_rule_reads_neither(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = Path("circuit")
    root = tmp_path / folder
    (root / "rules").mkdir(parents=True)
    (root / "schema.toml").write_text("""name = "circuit"
version = 1
crs = "OGC:CRS84"
[kind.Walk]
about = "A walk."
[kind.Walk.geometry]
holds = "point"
required = true
about = "Where the walk begins."
[kind.Walk.pace]
holds = "whole number"
about = "Steps per minute."
[kind.Walk.kerb]
links = "Kerb"
required = true
about = "A raised edge."
[kind.Kerb]
about = "A kerb."
[kind.Kerb.walk]
link = "Walk"
required = true
about = "A walk along this edge."
""")
    shutil.copy(PARK / "rules/walk_pace.toml", root / "rules")
    (root / "rules/walk_pace.py").write_text("""from circuit.kinds import Walk
from loxodrome.rules import AtMost, Measured, rule

@rule("walk.pace", version=1, limit=AtMost("max_pace"))
def walk_pace(walk: Walk) -> Measured:
    "Check the pace alone."
    return Measured(walk.pace)

EXAMPLES = []
""")
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    engine = fuzz(folder / "rules/walk_pace.py")
    layout = Layout(json.loads(schema_at(folder).layout), json.loads(engine.sections()))

    def connected(rows: Rows) -> None:
        for walk in rows["walk"]:
            assert walk["kerb"] and set(walk["kerb"]) <= {k["id"] for k in rows["kerb"]}
        for kerb in rows["kerb"]:
            assert kerb["walk"] in {w["id"] for w in rows["walk"]}

    for i in range(24):
        rows, _ = sample(engine, i)
        assert rows["walk"] and rows["kerb"]
        connected(rows)
        if edit := layout.edit(rows, i):
            connected(edit[0])
        for smaller in layout.smaller(rows):
            connected(smaller)


def test_two_clearances_beside_an_unknown_partner() -> None:
    engine = fuzz(PARK / "rules/chute_crossings.py")
    assert json.loads(engine.sections())[0]["format"] == 3
    rows, said = sample(engine, 0)
    first, missing, other = (row["id"] for row in rows["chute"])
    [gap] = said["gaps"]
    assert gap["reason"] == "missing_height" and gap["about"] == missing
    assert gap["key"] == f"chute.crossings/{first}@{missing}#2"
    assert [(f["key"], f["measured"]) for f in said["findings"]] == [
        (f"chute.crossings/{first}@{other}#1", 1499),
        (f"chute.crossings/{first}@{other}#3", 1498),
    ]
    assert not compare.selections(said, "chute.crossings")
    assert not compare.flips(said, said | {"findings": [], "gaps": [{"key": f"chute.crossings/{first}@{other}"}]})
    surveys = fuzz(PARK / "rules/chute_surveys.py")
    _, said = sample(surveys, 0)
    first, second = said["findings"][:2]
    assert first["key"].split("#")[0] == second["key"].split("#")[0]
    assert first["key"] != second["key"] and first["measured"] == second["measured"] == 1


def test_windows_never_pass_a_bare_chute() -> None:
    engine = fuzz(PARK / "rules/chute_bare.py")
    rng = random.Random(71)
    seen = set()

    def run(rows: Rows, mode: str) -> Rows:
        result = json.loads(engine.run(json.dumps(rows), mode, "", [[50000, 100000], []]))
        assert not result.get("stopped") and not result.get("invalid") and not result.get("holes")
        return dict(result)

    for _ in range(64):
        posts: list[Rows] = [dict(id=str(i), geometry=[rng.randrange(180000), 0]) for i in range(rng.randrange(18))]
        rows = dict(crs="OGC:CRS84", chute=[dict(id="C", geometry=[[0, 0, None], [179663, 0, None]])], post=posts)
        whole = run(rows, "whole")
        east = rng.randrange(220000)
        shell = [[-20000, -20000], [east, -20000], [east, 20000], [-20000, 20000]]
        part = dict(rows, covers=dict(shell=shell), post=[p for p in posts if p["geometry"][0] <= east])
        window = run(part, "pieces")
        assert not compare.window(whole, window)
        if window["gaps"]:
            seen.add("gap")
            assert window["gaps"][0]["reason"] == "outside_coverage"
        elif window["findings"]:
            [finding] = window["findings"]
            [original] = whole["findings"]
            assert finding["key"] == original["key"]
            assert 5 < finding["measured"] <= original["measured"]
            seen.add(finding.get("bound", "exact"))
        else:
            assert window["passed"] == ["chute.bare/C"]
            seen.add("pass")
    assert {"gap", "lower", "pass"} <= seen


def test_walk_past_the_horizon_and_unknown_branch() -> None:
    engine = fuzz(PARK / "rules/post_depth.py")
    rows, long = sample(engine, 0)
    chain = rows["corner"]
    assert len(chain) == 5 and [c["part_of"] for c in chain] == [c["id"] for c in chain[1:]] + [None]
    [cut] = long["findings"]
    assert (cut["measured"], cut["bound"]) == (4, "lower")
    _, short = sample(engine, 1)
    assert short["gaps"][0]["reason"] == "missing_link"
    _, decided = sample(engine, 2)
    [known] = decided["findings"]
    assert (known["measured"], known["bound"]) == (3, "lower")
    exact = known.copy()
    del exact["bound"]
    assert compare.differences(decided, decided | {"findings": [exact]}, {}, 0, False)


def test_band_ends_including_shared_and_exception() -> None:
    engine = fuzz(PARK / "rules/chute_band.py")
    seen = {}
    for i in range(25):
        rows, said = sample(engine, i)
        if len(rows["chute"]) != 2 or not (said["passed"] or said["findings"]):
            continue
        a, b = rows["chute"]
        gap = a["geometry"][0][2] - b["geometry"][0][2]
        seen[a["staffed"], gap] = bool(said["findings"])
    for staffed, low, high in [(False, 1000, 3000), (True, 1200, 2800)]:
        for edge in (low, high):
            for gap in (edge - 1, edge, edge + 1):
                assert seen[staffed, gap] == (low < gap < high)


def test_shared_passage_and_strict_end() -> None:
    for name in ("post_room", "post_clear"):
        engine = fuzz(PARK / f"rules/{name}.py")
        limit = json.loads(engine.sections())[0]["rule"]["limit"]
        assert limit["shared"] == "passage_mm"
        for i, mm in enumerate((1500, 1499, 1501), 8):
            rows, said = sample(engine, i)
            position = rows["post"][0]["geometry"]
            assert core.fuzz_xy(position[0], position[1], 0)[1] * 1000 == pytest.approx(mm, abs=0.06)
            if mm < 1500:
                assert {f["measured"] for f in said["findings"]} == {mm}
            else:
                assert said["passed"] and not said["findings"]
    engine = fuzz(PARK / "rules/post_load.py")
    assert sample(engine, 0)[1]["findings"][0]["measured"] == 2
    assert sample(engine, 1)[1]["passed"]
    assert sample(engine, 2)[1]["findings"][0]["measured"] == 3


@pytest.mark.parametrize("key", ["age_group", "corner"])
def test_none_selector(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str) -> None:
    folder = Path(f"none_{key}")
    root = tmp_path / folder
    (root / "rules").mkdir(parents=True)
    shutil.copy(PARK / "schema.toml", root)
    code = (PARK / "rules/net_tested.py").read_text().replace("tests.park.kinds", f"{folder}.kinds")
    (root / "rules/net_tested.py").write_text(code)
    (root / "rules/net_tested.toml").write_text(f"""severity="error"
min_weight_kg=100
why="one child"
except=[{{where={{{key}=false}}, min_weight_kg=200}}]
""")
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    engine = fuzz(folder / "rules/net_tested.py")
    assert sample(engine, 1)[0]["net"][0][key] is not None
    rows, said = sample(engine, 4)
    assert rows["net"][0][key] is None
    assert said["exceptions"] == [0] and said["findings"][0]["limit"]["where"] == {key: None}


def test_unresolved_written_entry() -> None:
    engine = fuzz(PARK / "rules/frame_posts.py")
    assert sample(engine, 2)[1]["findings"][0]["measured"] == 3
    rows, said = sample(engine, 0, True)
    assert said["invalid"][0]["rule"] == "schema.missing_target"
    a, missing, b = rows["net"][0]["posts"]
    assert a == b and a in {row["id"] for row in rows["post"]} and missing not in {row["id"] for row in rows["post"]}
    assert said["findings"][0]["measured"] == 3


def test_selected_end_cannot_go_silent() -> None:
    engine = fuzz(PARK / "rules/post_pair.py")
    layout = Layout(json.loads(schema_at(PARK).layout), json.loads(engine.sections()))
    for i in (8, 9):
        rows, whole = sample(engine, i)
        [a, b] = [p["id"] for p in rows["post"]]
        key = f"post.pair/{a}@{b}"
        wanted = compare.selections(whole, "post.pair")
        assert wanted == {a: {key}, b: {key}}
        for end in (b, a):
            selected = json.loads(engine.run(json.dumps(rows), "selected", json.dumps(end), [[], []]))
            assert selected["calls"] == 1 and not compare.silent(wanted[end], selected)
            if end == b:
                [gap] = selected["gaps"]
                assert (gap["key"], gap["reason"], gap["about"]) == (key, "owner_not_selected", a)
                assert not selected["passed"] and not selected["findings"]
                assert compare.silent(wanted[end], selected | {"gaps": []}) == [key]
            else:
                assert selected["passed"] == whole["passed"] and selected["findings"] == whole["findings"]
        changed, undo = layout.rename(rows)
        assert changed != rows
        after = json.loads(engine.run(json.dumps(changed), "whole", "", [[], []]))
        assert not compare.change(whole, after, undo)
