"""Test raw coverage input and details of real host reports beyond native example matching."""

import json
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import patch

from overlay import coverage
from shapely import box
from shapely.errors import GEOSException

BUILD = Path("target/try")
SQUARE = box(0, 0, 4, 4)
HOLE = box(1, 1, 3, 3)
FRAME = SQUARE.difference(HOLE)


def _judge(name: str, rows: dict[str, Any]) -> dict[str, Any]:
    result = json.loads(
        subprocess.check_output(
            ["../../target/release/lox-judge", BUILD / "schema.json", "/dev/stdin", BUILD / f"{name}.wasm"],
            input=json.dumps(rows),
            text=True,
        )
    )
    assert not result["problems"] and not result["stopped"] and not result["tried"]["stopped"]
    return dict(result["tried"])


def _gaps(rows: dict[str, Any]) -> list[str]:
    tried = _judge("qg09", rows)
    assert not tried["gaps"] and not tried["not_in_data"]
    return [f["key"] for f in tried["findings"]]


def test_central_hole() -> None:
    """Good and bad from the actual polygons, plus an unclosed frame and an island."""
    assert _gaps(coverage([FRAME], [HOLE])) == []
    assert _gaps(coverage([FRAME])) == ["trial.qg09/gap0"]
    sides = [box(0, 0, 4, 1), box(0, 3, 4, 4), box(0, 1, 1, 3), box(3, 1, 4, 3)]
    assert len(_gaps(coverage(sides))) == 1
    assert not _gaps(coverage(sides[:-1]))
    assert not _gaps(coverage([FRAME, HOLE]))
    assert len(_gaps(coverage([FRAME, box(1.5, 1.5, 2.5, 2.5)]))) == 1
    assert len(_gaps(coverage([FRAME, box(6, 0, 10, 4).difference(box(7, 1, 9, 3))]))) == 2


def test_overlay_gates() -> None:
    """Missing input and overlay failure both stop judgment. Empty input has no void."""
    with patch("overlay.union_all", side_effect=GEOSException("failed overlay")):
        failed = coverage([FRAME])
    for rows in (coverage([None]), failed):
        result = _judge("qg09", rows)
        assert not result["findings"]
        assert result["gaps"] or result["not_in_data"]
    assert not _gaps(coverage([]))


def test_global_postal_elimination() -> None:
    """A remote match removes p1, two local boxes can both use p2 and neither should name p3."""
    rows = {
        "vertex": [{"id": f"v{i}", "x_m": x, "y_m": 0} for i, x in enumerate([0, 1, 20, 30, 200])],
        "mailbox": [
            {"id": name, "at": [[0, 0]], "spot": point, "code": code, "register": ["p3", "p2", "p1"]}
            for name, point, code in [("one", "v0", None), ("two", "v1", None), ("far", "v4", "r")]
        ],
        "official": [{"id": f"p{i}", "spot": f"v{i}", "code": "r" if i == 1 else None} for i in (1, 2, 3)],
        "postal_ref": [{"id": "r", "boxes": ["far"], "entries": ["p1"]}],
    }
    result = _judge("os21", rows)
    assert not result["gaps"]
    assert sorted(item["subjects"] for item in result["findings"]) == [["one", "p2"], ["two", "p2"]]


def test_one_seam_with_both_a_gap_and_a_finding() -> None:
    """Keep the missing first target and the failed second target on the same source."""
    rows = {
        "seam": [{"id": "Q", "at": [[0, 0]], "a": "a", "b": "b", "targets": ["0", "1"]}],
        "lane_end": [{"id": "0", "a": "a", "b": "missing"}, {"id": "1", "a": "c", "b": "d"}],
        "vertex": [
            {"id": "a", "x_m": 0, "y_m": 0},
            {"id": "b", "x_m": 0, "y_m": 4},
            {"id": "missing", "y_m": 4},
            {"id": "c", "x_m": 1, "y_m": 0},
            {"id": "d", "x_m": 1, "y_m": 4},
        ],
    }
    result = _judge("od27", rows)
    assert [(gap["subject"], gap["reason"]) for gap in result["gaps"]] == [("Q", "missing_value")]
    assert [(f["key"], f["measured"]) for f in result["findings"]] == [("trial.od27/Q/1", -1)]
    for v in rows["vertex"]:
        v.pop("x_m", None)
    result = _judge("od27", rows)
    assert not result["findings"]
    assert result["gaps"] or result["not_in_data"]


def test_all_rules_on_one_map() -> None:
    """Run the supplied G, B and M inputs together, preserving deliberately unresolved IDs."""
    from collections import defaultdict

    from bench import _add

    rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    modules = sorted(BUILD.glob("*.wasm"))
    assert len(modules) == 24
    expected = {}
    for i, module in enumerate(modules):
        data = json.loads(module.with_suffix(".json").read_text())
        for j, example in enumerate(data["examples"][:3]):
            for subject, value in _add(rows, i * 3 + j, example).items():
                expected[data["rule"]["id"], subject] = value
    result = json.loads(
        subprocess.check_output(
            ["../../target/release/lox-judge", BUILD / "schema.json", "/dev/stdin", *modules],
            input=json.dumps(rows),
            text=True,
        )
    )
    assert not result["problems"] and not result["stopped"]
    report = result["tried"]
    assert not report["stopped"] and not report["not_in_data"]
    actual = {(f["rule"], f["key"].split("/", 1)[1]): f["measured"] for f in report["findings"]}
    actual.update({(g["rule"], g["subject"]): None for g in report["gaps"]})
    assert len(report["findings"]) == 24
    assert len(report["gaps"]) == 25  # Both stream vertices lack incidence in the unclassified example.
    assert actual == expected
