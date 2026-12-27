"""Boundaries in executable code, pasteable coverage witnesses and closed windows."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.maps import Layout
from loxodrome.rules.fuzz.worker import _module
from loxodrome.rules.load import schema_at

PARK = Path("tests/park")
LOX = Path(".venv/bin/lox").resolve()


def test_single_millimetre(tmp_path: Path) -> None:
    """Run the warning as a real Example, then check it detects the reversal."""
    shutil.copy(PARK / "schema.toml", tmp_path)
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/__init__.py").touch()
    shutil.copy(PARK / "rules/post_clear.toml", tmp_path / "rules")
    path = Path("rules/post_clear.py")
    source = (PARK / path).read_text().replace("tests.park.kinds", "kinds")

    def run(text: str, *args: str, status: int = 0) -> dict[str, Any]:
        (tmp_path / path).write_text(text)
        result = subprocess.run(
            [LOX, "fuzz", path, "--cases", "8", "--json", *args],
            cwd=tmp_path,
            capture_output=True,
            text=True,
        )
        assert result.returncode == status, result.stdout + result.stderr
        return dict(json.loads(result.stdout)["rules"][0])

    assert not run(source)["literals"]["numbers"][0]["accepted"]
    # Remove the two boundary examples to exercise the original coverage hole.
    source = (
        source[: source.index('    Example(\n        "Just inside')]
        + source[source.index('    Example(\n        "The nearest one of any kind') :]
    )
    original = run(source)["literals"]["numbers"][0]
    below = next(s for s in original["suggestions"] if 299 in s["alternatives"])
    assert "0.2995" in below["example"] and below["example"].count("fails(") == 2
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; from loxodrome.rules.fuzz.builds import _module; "
            "Path('clean.wasm').write_bytes(_module(Path('rules/post_clear.py')))",
        ],
        cwd=tmp_path,
        check=True,
    )
    mutant = source.replace("mm(300)", "mm(299)")
    failure = run(mutant, "--against", "clean.wasm", status=1)["failure"]
    assert failure["check"] == "against" and failure["minimal"]
    assert len(failure["differences"]) == len(failure["map"]["post"]) == 2
    assert not failure["actual"]["findings"] and len(failure["expected"]["findings"]) == 2
    advice = run(mutant)["literals"]
    [number] = [n for n in advice["numbers"] if n["count"] == 299]
    assert number["line"] == 30 and number["file"].endswith("post_clear.py")
    assert number["unit"] == "mm" and number["accepted"] == [300, 298]
    above = next(s for s in number["suggestions"] if 300 in s["alternatives"])
    assert above["witness"]["map"] == failure["map"]
    assert "0.2995" in above["example"] and "0.2995" in failure["example"]
    assert "fails(" not in above["example"] and failure["example"].count("fails(") == 2
    # Each side's Example must pass in every orientation for that version.
    for text, example, remaining in [(mutant, above["example"], 298), (source, failure["example"], 301)]:
        pasted = text.rstrip()[:-1] + "\n" + example + "\n]\n"
        report = run(pasted)["literals"]
        assert report["numbers"][0]["accepted"] == [remaining]


def test_aim_at_each_number() -> None:
    layout = schema_at(PARK).layout
    module = _module(PARK / "rules/post_clear.py")
    engine = core.Fuzzer(layout, [module], [], {})
    section = json.loads(engine.sections())[0]
    assert [(n["count"], n["unit"]) for n in section["literals"]] == [(300, "mm"), (1, ""), (0, "mm"), (2, "m")]
    site = section["literals"][0]
    distances = []
    for i in range(site["first"], site["first"] + 5):
        case = json.loads(engine.map(23, i, False))
        a, b = [core.fuzz_xy(row["geometry"][0], row["geometry"][1], 0) for row in case["post"]]
        distances.append(abs(a[1] - b[1]) * 1000)
    assert sorted(distances) == pytest.approx([299, 299.5, 300, 300.5, 301], abs=0.06)
    with pytest.raises(ValueError, match="does not match"):
        core.shifted(module, [site["site"]], 301000, 299000)
    with pytest.raises(ValueError, match="missing"):
        core.shifted(module, [[1000, 0]], 300000, 299000)

    # Growing the count from one signed LEB byte to two must keep all
    # subsequent code intact. The existing two-post example then fails.
    count = section["literals"][1]
    changed = core.shifted(module, [count["site"]], 1, 64)
    assert engine.examples_pass()
    assert not core.Fuzzer(layout, [changed], [], {}).examples_pass()

    # A raw Rust module or an older build need not have source locations.
    stripped = core.shifted(module, [site["site"]], 300000, 299000)
    assert not json.loads(core.Fuzzer(layout, [stripped], [], {}).sections())[0].get("literals")

    counts = core.Fuzzer(layout, [_module(PARK / "rules/post_passage.py")], [], {})
    start = next(n["first"] for n in json.loads(counts.sections())[0]["literals"] if n["count"] == 2)
    sizes = [len(json.loads(counts.map(1, i, False))["slide"][0]["posts"]) for i in range(start, start + 5)]
    assert set(sizes) == {1, 2, 3}

    measures = [m.read_bytes() for m in (PARK / "measures").glob("*.wasm")]
    shares = core.Fuzzer(layout, [_module(PARK / "rules/slide_total.py")], measures, {})
    values = json.loads(shares.sections())[0]["literals"]
    share = next(n for n in values if n["of"] == "share")
    assert share["count"] == 0.5 and share["line"] == 14
    starts = []
    for i in range(share["first"], share["first"] + 5):
        case = json.loads(shares.map(1, i, False))
        xy = case["slide"][1]["geometry"][0]
        starts.append(core.fuzz_xy(xy[0], xy[1], 0)[1])
    assert sorted(starts) == pytest.approx([0.049, 0.0495, 0.05, 0.0505, 0.051], abs=0.00006)


def test_window_tangent_crossing_and_links() -> None:
    schema = schema_at(PARK).layout
    engine = core.Fuzzer(schema, [_module(PARK / "rules/post_room.py")], [], {})
    layout = Layout(json.loads(schema), json.loads(engine.sections()))
    data = json.loads(engine.map(1, 0, False))
    for table in layout.fields:
        data[table] = []
    edge = 179_999_999_999
    east = -179_999_900_000
    west = edge - 100000
    data["post"] = [
        {"id": "on", "geometry": [edge, 0]},
        {"id": "far", "geometry": [west, 0]},
        {"id": "kept", "geometry": [west, 100]},
    ]
    data["slide"] = [
        {"id": "touch", "geometry": [[edge, 0], [west, 0]], "posts": ["kept", "kept"]},
        {"id": "cross", "geometry": [[west, 0], [east, 0]], "posts": ["on"]},
        {"id": "away", "geometry": [[west, 0], [west, 500]], "posts": ["far"]},
    ]
    part, touches = layout.window(data, 0)
    assert part["covers"]["shell"][0][0] == edge and part["covers"]["shell"][1][0] < 0
    assert touches == 2 and part["slide"] == data["slide"][:2]
    assert [r["id"] for r in part["post"]] == ["on", "kept"]
    assert len(data["post"]) == len(data["slide"]) == 3
    result = json.loads(engine.run(json.dumps(part), "whole", "", [[], []]))
    assert not result["invalid"] and result["passed"] == []
    assert {g["reason"] for g in result["gaps"]} == {"outside_coverage"}
    assert compare.window({"passed": ["r/A@B"]}, {"passed": ["r/A@B", "r/A@B", "r/A@C"]}) == ["r/A@B", "r/A@C"]
    assert not compare.window({"passed": ["r/A@B", "r/A@B"]}, {"passed": ["r/A@B"]})


def test_window_observes_passes_and_gaps() -> None:
    def run(*args: str) -> dict[str, Any]:
        command = [str(LOX), "fuzz", str(PARK / "rules/post_room.py"), "--json", *args]
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        return dict(json.loads(result.stdout)["rules"][0])

    checks = run()["checks"]
    assert checks["window"] == 64
    assert all(checks[k] for k in ("window_smaller", "window_touches", "window_passes", "outside_coverage"))
    skipped = run("--cases", "5", "--skip", "post.room=window")
    assert skipped["skipped"] == ["window"] and "window" not in skipped["checks"]


def test_window_detects_a_false_claim_on_the_outline() -> None:
    """Two touching frames fail. Silently lose one and the post would pass."""
    schema = schema_at(PARK).layout
    engine = core.Fuzzer(schema, [_module(PARK / "rules/post_load.py")], [], {})
    layout = Layout(json.loads(schema), json.loads(engine.sections()))
    data = json.loads(engine.map(1, 0, False))
    for table in layout.fields:
        data[table] = []
    data["post"] = [{"id": "p", "geometry": [0, 0]}]
    data["slide"] = [
        {"id": name, "geometry": [[0, 0], [0, y]], "age_group": "toddlers", "posts": ["p"]}
        for name, y in (("a", 8000), ("b", -8000))
    ]

    def judge(rows: dict[str, Any]) -> dict[str, Any]:
        return dict(json.loads(engine.run(json.dumps(rows), "whole", "", [[], []])))

    whole = judge(data)
    assert whole["findings"][0]["key"] == "post.load/p"
    part, touches = layout.window(data, 3)
    assert touches == 3
    assert not compare.window(whole, judge(part))
    # Deliberately break "world", without weakening the claim.
    part["slide"].pop()
    assert compare.window(whole, judge(part)) == ["post.load/p"]
    assert not compare.differences(
        {"findings": [], "gaps": [], "not_in_data": {}, "passed": ["x"]},
        {"findings": []},
        {},
        0,
        True,
    )
    assert compare.differences(
        {"findings": [], "gaps": [], "not_in_data": {}, "passed": ["x"]},
        {"findings": [], "gaps": [], "not_in_data": {}, "passed": []},
        {},
        0,
        False,
    )
