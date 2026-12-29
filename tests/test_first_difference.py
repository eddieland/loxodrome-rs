"""A changing report is evidence only if both modules repeat the decision."""

from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules.difference import compare, evidence
from loxodrome.rules.difference.record import capture, compile_rule, load
from loxodrome.rules.difference.sites import declaration

PARK = Path("tests/park")
RULE = PARK / "rules/post_room.py"
KEY = "post.room/P@C"
Record = dict[str, Any]


@pytest.fixture(scope="module")
def runs() -> tuple[Record, Record]:
    build = compile_rule(RULE, make=False)
    return capture(build, KEY, PARK / "results.json"), capture(build, KEY, PARK / "results.json", PARK / "room.toml")


def test_profile_difference_retains_a_referenced_post(runs: tuple[Record, Record]) -> None:
    before, after = runs
    result = compare(before, after)
    assert result["status"] == "different", result["reason"]
    step = result["steps"][result["first"]]
    assert step["kind"] == "limit"
    [comparison] = evidence(before)["comparisons"]
    assert comparison["raw"] == 1658.614 and comparison["comparison"] == "rounded"
    assert comparison["limit"] == 1500 and comparison["result"] == "pass"
    assert {r["id"] for r in result["after"]["occurrence"]["things"]} == {"P", "C", "Q"}
    assert step["before"]["code"]["layer"] == "schema"
    assert step["after"]["code"]["line"] == 3
    assert step["after"]["measured"] == 1659
    assert step["after"]["limit"] == 1800
    assert result["reduction"]["minimum"]
    assert [row["id"] for row in result["after"]["map"]["slide"]] == ["C"]
    assert [row["id"] for row in result["after"]["map"]["post"]] == ["P", "Q"]
    assert len(json.loads(after["rows"])["slide"]) == 4
    assert all(event["code"]["line"] > 0 for event in result["after"]["events"] if event.get("code"))
    assert compare(before, before)["status"] == "same"


def test_refuse_mixed_or_stale_evidence(runs: tuple[Record, Record]) -> None:
    before, after = runs
    for field, value in [("engine", "other"), ("key", "post.room/P@B"), ("format", 2), ("report", {}), ("rows", "{}")]:
        assert compare(before, dict(after, **{field: value}))["status"] == "cannot tell"
    stale = deepcopy(after)
    stale["build"]["sources"][str(RULE)] = "\n" + stale["build"]["sources"][str(RULE)]
    assert compare(before, stale)["status"] == "cannot tell"
    stale = deepcopy(after)
    stale["evidence"]["occurrences"][0]["code"]["line"] += 1
    assert compare(before, stale)["status"] == "cannot tell"


def test_declaration_sites_use_the_literal_limit() -> None:
    for lang in ("py", "rs", "ts"):
        p = PARK / f"rules/post_tether.{lang}"
        text = p.read_text()
        side = {"main": str(p), "sources": {str(p): text}}
        site = declaration(side, "max_tether_mm", exact=True)
        assert site and "exact" in text.splitlines()[site["line"] - 1]
        assert declaration(side, "not_a_limit") is None
        side["sources"] = {str(p): text + "\n" + text}
        assert declaration(side, "max_tether_mm") is None


def test_cli_in_an_empty_directory(tmp_path: Path) -> None:
    lox = Path(".venv/bin/lox").absolute()
    first, second = (tmp_path / name for name in ("first.loxdec", "second.loxdec"))
    args: list[Path | str] = [lox, "record", KEY, RULE, "--map", PARK / "results.json", "--out"]
    subprocess.run([*args, first], check=True)
    subprocess.run([*args, second, "--profile", PARK / "room.toml"], check=True)
    output = subprocess.run(
        [lox, "difference", first, second, "--maps", "small", "--html", "one.html", "--json"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(output.stdout)
    assert data["status"] == "different"
    assert "room.toml:3" in (tmp_path / "one.html").read_text()
    assert json.loads((tmp_path / "small/before.json").read_text()) == data["before"]["map"]
    mismatch = subprocess.run(
        [lox, "record", "post.clear/P", RULE, "--map", PARK / "results.json", "--out", tmp_path / "wrong", "--json"],
        capture_output=True,
        text=True,
    )
    assert mismatch.returncode == 2 and json.loads(mismatch.stdout)["status"] == "cannot tell"
    lost = load(first)
    second.write_bytes(second.read_bytes()[:-1])
    failure = subprocess.run([lox, "difference", first, second, "--json"], capture_output=True, text=True)
    assert failure.returncode == 2 and json.loads(failure.stdout)["status"] == "cannot tell"
    assert subprocess.run([lox, "difference", first, second, "--html", first]).returncode == 2
    assert load(first) == lost


@pytest.mark.parametrize(
    ("key", "source", "reason"),
    [(KEY, RULE, "crs"), ("post.stops/P", PARK / "rules/post_stops.ts", "index out of bounds")],
)
def test_incomplete_record_has_a_reason(tmp_path: Path, key: str, source: Path, reason: str) -> None:
    empty = tmp_path / "empty.json"
    empty.write_text("{}")
    rows = empty if key == KEY else PARK / "results.json"
    path = tmp_path / "incomplete.loxdec"
    args: list[str | Path] = [".venv/bin/lox", "record", key, source, "--map", rows, "--out", path]
    for flags in (("--json",), ()):
        result = subprocess.run([*args, *flags], capture_output=True, text=True)
        assert result.returncode == 2 and not path.exists()
        if flags:
            error = json.loads(result.stdout)
            assert error["status"] == "cannot tell" and reason in error["reason"]
        else:
            assert "cannot tell" in result.stderr and reason in result.stderr
