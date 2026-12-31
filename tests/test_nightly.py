"""A report is evidence only for comparisons actually made."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.errors import Diagnostic
from loxodrome.rules.load import Use

from example.judge import judge
from example.nightly.gate import ready
from example.nightly.run import PARK, compare, night, versions
from example.nightly.sheet import sheet
from example.nightly.source import Row, answers, chutes, pits, seed, west

NOW = 1780354800
FIRST = "2026-06-01T15:00:00Z"
NEXT = "2026-06-02T15:00:00Z"


def test_ordinary_reports_cannot_tell_a_pass_from_a_missing_pit() -> None:
    park = Use(PARK, only=PARK / "rules/pit_depth.py")
    rows: Row = {"crs": "OGC:CRS84", "units": {"pit": {"depth": "mm"}}, "pit": []}
    empty = judge(park, rows)
    assert "passed" not in empty and "passed" not in empty["tried"]
    pit: Row = {"id": "P", "geometry": [0, 0], "depth": 300}
    rows["pit"] = [pit]
    assert judge(park, rows) == empty
    assert judge(park, rows, record_passes=True)["passed"] == ["pit.depth/P"]
    pit["depth"] = None
    assert judge(park, rows) == empty
    assert judge(park, rows, record_passes=True)["passed"] == []


def test_passing_pairs_use_the_finding_key_and_keep_repeats() -> None:
    use = Use(Path("tests/park"), only=Path("tests/park/rules/post_near.py"))
    rows = json.loads(Path("tests/park/single.json").read_text())
    rows["slide"][0].update(id="S/%", posts=["P@", "P@"])
    rows["post"][0]["id"] = "P@"
    failures = judge(use, rows, record_passes=True)
    assert not failures["passed"]
    rows["post"][0]["geometry"][1] = 0
    passed = judge(use, rows, record_passes=True)
    assert passed["passed"] == [item["key"] for item in failures["findings"]] == ["post.near/S%2F%25/P%40"] * 2
    run = {"versions": versions(use), "rows": {"search": []}}
    before = {**run, "data_utc": FIRST, "report": failures}
    after = {**run, "data_utc": NEXT, "report": passed}
    assert compare(before, after)["fixed"] == ["post.near/S%2F%25/P%40"]
    passed["passed"].pop()
    assert not compare(before, after)["fixed"]


def test_one_loader_per_kind(tmp_path: Path) -> None:
    seed(tmp_path / "park.db")
    with closing(sqlite3.connect(tmp_path / "park.db")) as db:
        survey = west(db)
        a, b = survey["pit"]
        assert a == {"id": "PA", "geometry": [5123000000, 52340000000], "depth": 250}
        assert b["depth"] == 300
        mat, unknown, *_ = pits(db, "east")
        xs, ys = zip(*survey["covers"]["shell"])
        assert min(xs) < a["geometry"][0] < b["geometry"][0] < max(xs) < mat["geometry"][0]
        assert min(ys) < a["geometry"][1] < max(ys)
        assert mat["depth"] is None and "depth" not in unknown
        [chute] = chutes(db)
        assert chute == {
            "id": "CA",
            "into": "PA",
            "geometry": [[5123050000, 52340000000], [5123030000, 52340001000], [5123010000, 52340000000]],
        }


def test_two_rounds_and_receivers(tmp_path: Path) -> None:
    calls = []

    def ask(pit: str) -> list[tuple[str, int]]:
        calls.append(pit)
        if pit == "PF":
            raise TimeoutError
        return [("last", NOW - 100), ("first", NOW - 3000000)] if pit == "PA" else []

    source = tmp_path / "park.db"
    seed(source)
    saved = night(source, tmp_path, NOW, ask)
    run = json.loads(saved.read_text())
    assert calls == ["PA", "PE", "PF"]
    assert run["data_utc"] == "2026-06-01T15:00:00Z"
    assert run["versions"]["schema"] == 1
    assert run["versions"]["rules"]["search.recent"]["version"] == 1
    assert "min_visits" in run["versions"]["rules"]["search.recent"]["settings"]
    assert [s["state"] for s in run["rows"]["search"]] == ["found", "empty", "failed", "unasked"]
    assert len(run["rows"]["visit"]) == 2
    report = run["report"]
    assert report["passed"] == ["pit.depth/PB", "search.recent/all-inspections%2Fv1%2FPA"]
    assert not report["stopped"] and not report["tried"]["stopped"]
    assert [f["key"] for f in report["tried"]["findings"]] == ["chute.exit/CA"]
    assert [f["key"] for f in report["findings"]][-1] == "search.recent/all-inspections%2Fv1%2FPE"
    assert [g["subjects"][0] for g in report["gaps"]] == ["PD", "all-inspections/v1/PF", "all-inspections/v1/PG"]
    assert not ready(saved)
    csv_file = io.StringIO()
    sheet(saved, csv_file)
    assert {row["search"] for row in csv.DictReader(io.StringIO(csv_file.getvalue()))} == {
        "",
        "failed",
        "empty",
        "unasked",
    }
    calls.clear()
    again = json.loads(night(source, tmp_path, NOW + 10, ask).read_text())
    assert calls == ["PF", "PG"]
    assert [s["asked_s"] for s in again["rows"]["search"]] == [NOW, NOW, NOW + 10, NOW + 10]
    assert again["previous"] == saved.name
    assert "search.recent/all-inspections%2Fv1%2FPG" in again["changes"]["changed"]
    assert "pit.depth/PA" in again["changes"]["still"]

    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET sand_cm=30 WHERE tag IN ('A','D')")
        db.execute("UPDATE landing SET sand_cm=24 WHERE tag='B'")
        db.execute("DELETE FROM landing WHERE tag='E'")
        db.execute("UPDATE export SET taken_utc=?", (NEXT,))
    third = night(source, tmp_path, NOW + 86400, ask)
    result = json.loads(third.read_text())
    assert result["changes"]["new"] == ["pit.depth/PB", "search.recent/all-inspections%2Fv1%2FPB"]
    assert result["changes"]["fixed"] == ["pit.depth/PA"]
    assert "pit.depth/PE" in result["changes"]["gone"]
    out = io.StringIO()
    sheet(third, out)
    statuses = {item["key"]: item["status"] for item in csv.DictReader(io.StringIO(out.getvalue()))}
    assert statuses["pit.depth/PA"] == "fixed" and statuses["pit.depth/PE"] == "unconfirmed"


def test_cached_reply_has_its_original_age() -> None:
    calls: list[str] = []

    def ask(pit: str) -> list[tuple[str, int]]:
        calls.append(pit)
        return [("V", NOW - 100)]

    with closing(sqlite3.connect(":memory:")) as cache:
        evidence = answers(cache, ["PA", "PA"], NOW, ask, 1)
        assert answers(cache, ["PA"], NOW + 1, ask, 0)["search"][0]["asked_s"] == NOW
        assert answers(cache, ["PA"], NOW + 86400, ask, 1)["search"][0]["asked_s"] == NOW + 86400
        assert calls == ["PA", "PA"]
    park = Use(PARK, only=PARK / "rules/search_recent.py")
    rows = {"crs": "OGC:CRS84", "pit": [{"id": "PA", "geometry": [0, 0]}], **evidence}
    for age in (-1, 86400, 86401):
        evidence["search"][0]["as_of_s"] = NOW + age
        report = judge(park, rows, record_passes=True)
        assert bool(report["passed"]) == (age == 86400)
        assert bool(report["gaps"]) == (age != 86400)


def test_mat_with_a_leftover_depth_does_not_prove_a_fix(tmp_path: Path) -> None:
    source = tmp_path / "park.db"
    seed(source)
    night(source, tmp_path, NOW)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET surface='mat', sand_cm=30 WHERE tag='A'")
        db.execute("UPDATE export SET taken_utc=?", (NEXT,))
    run = json.loads(night(source, tmp_path, NOW + 1).read_text())
    pit = next(row for row in run["rows"]["pit"] if row["id"] == "PA")
    assert pit["depth"] is None
    assert "pit.depth/PA" in run["changes"]["gone"]
    assert "pit.depth/PA" not in run["changes"]["fixed"]


def test_schema_and_trial_are_preserved(tmp_path: Path) -> None:
    source = tmp_path / "park.db"
    seed(source)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET sand_cm=35 WHERE surface='sand'")
        db.execute("UPDATE landing SET north_udeg=91000000 WHERE tag='E'")
    before = night(source, tmp_path, NOW)
    assert not ready(before)
    run = json.loads(before.read_text())
    [problem] = run["report"]["findings"]
    assert problem["rule"] == "schema.geometry" and problem["row"] == 5
    assert run["report"]["gaps"][0]["cause"] == problem["key"]
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET north_udeg=52340000 WHERE tag='E'")
    after = night(source, tmp_path, NOW + 1)
    assert ready(after)
    fixed = json.loads(after.read_text())
    assert not fixed["changes"]["fixed"]
    assert fixed["report"]["tried"]["findings"]


def test_no_credit_for_a_stopped_rule_or_changed_terms(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "park.db"
    seed(source)
    first = json.loads(night(source, tmp_path, NOW, budget=0).read_text())
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET sand_cm=40")
        db.execute("UPDATE export SET taken_utc=?", (NEXT,))
    after = json.loads(night(source, tmp_path, NOW + 1).read_text())
    changed = deepcopy(after)
    changed["versions"]["rules"]["pit.depth"]["version"] += 1
    assert not compare(first, changed)["fixed"]

    def stop(*args: Any) -> list[Diagnostic]:
        return [Diagnostic("broken example", "E004")]

    monkeypatch.setattr("example.judge.diagnostics", stop)
    stopped = night(source, tmp_path, NOW + 2)
    assert not ready(stopped)
    run = json.loads(stopped.read_text())
    assert run["report"]["stopped"] and run["report"]["tried"]["stopped"]
    for part in (run["report"], run["report"]["tried"]):
        assert all(stop["code"] == "E004" for stop in part["stopped"])
    assert not compare(first, run)["fixed"]


def test_run_from_the_command_line(tmp_path: Path) -> None:
    cmd = [sys.executable, "-m", "example.nightly"]
    saved = subprocess.check_output([*cmd, tmp_path], text=True).strip()
    for receiver, status, message in [("sheet", 0, "pit.depth/PA"), ("gate", 1, "no")]:
        result = subprocess.run([*cmd[:2], cmd[2] + "." + receiver, saved], text=True, capture_output=True)
        assert result.returncode == status and message in result.stdout


def test_saved_run_is_enough_even_after_the_survey_is_closed(tmp_path: Path) -> None:
    source = tmp_path / "park.db"
    seed(source)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET sand_cm=30 WHERE tag='D'")
    saved = night(source, tmp_path, NOW, lambda pit: [("today", NOW)], budget=4)
    assert ready(saved)
    run = json.loads(saved.read_text())
    # Even a report with no errors loses its authority without a comparison.
    run["report"]["passed"].remove("search.recent/all-inspections%2Fv1%2FPA")
    incomplete = tmp_path / "incomplete.json"
    incomplete.write_text(json.dumps(run))
    assert not ready(incomplete)
    run["report"]["not_in_data"] = {"pit.depth": 1}
    incomplete.write_text(json.dumps(run))
    csv_file = io.StringIO()
    sheet(incomplete, csv_file)
    assert "not_in_data" in csv_file.getvalue()


def test_a_late_stop_discards_even_passes_already_measured() -> None:
    use = Use(PARK, only=PARK / "rules/pit_depth.py")
    loaded = use.rule("pit.depth")
    measure = loaded.judge
    called = []

    def stop_at_b(pit: Any) -> Any:
        called.append(pit.id)
        if pit.id == "PB":
            raise ValueError("cannot finish")
        return measure(pit)

    loaded.judge = stop_at_b
    rows = {
        "crs": "OGC:CRS84",
        "units": {"pit": {"depth": "mm"}},
        "pit": [{"id": code, "geometry": [0, 0], "depth": 300} for code in ("PA", "PB")],
    }
    report = judge(use, rows, record_passes=True)
    assert called[-2:] == ["PA", "PB"]
    assert "cannot finish" in report["stopped"][0]["why"]
    assert not report["passed"]


def test_a_switch_in_the_settings_needs_a_named_allowance(tmp_path: Path) -> None:
    net = Use(Path("tests/park"), only=Path("tests/park/rules/net_tested.py"))
    rows: Row = {
        "crs": "OGC:CRS84",
        "units": {"net": {"tested_with": "kg"}},
        "net": [{"id": "N", "geometry": [[0, 0], [1000, 0]], "age_group": "all", "tested_with": 300, "corner": "old"}],
        "corner": [{"id": "old", "part_of": None}],
        "pit": [{"id": "P", "geometry": {"shell": [[0, 0], [1000, 0], [1000, 1000]]}}],
    }
    finished: dict[str, str] = {}
    off = judge(net, rows, record_passes=True, finished=finished)
    assert not off["passed"] and not off["findings"] and not off["gaps"] and not off["stopped"]
    path = tmp_path / "run.json"
    run = {
        "versions": versions(net),
        "rows": rows,
        "required": ["net.tested"],
        "rule_kinds": {"net.tested": "net"},
        "finished": {"report": finished},
        "plan": off,
        "report": off,
    }
    path.write_text(json.dumps(run))
    assert not ready(path)
    assert ready(path, allow_off=["net.tested"])
    rows["net"][0]["corner"] = None
    assert judge(net, rows, record_passes=True)["passed"] == ["net.tested/N"]


def test_an_emitted_target_can_pass() -> None:
    room = Use(Path("tests/park"), only=Path("tests/park/rules/post_room.py"))
    frames = json.loads(Path("tests/park/three.json").read_text())
    emitted = judge(room, frames, record_passes=True)
    assert emitted["findings"] and emitted["passed"] == ["post.room/P%40%2F%25@C%2F%252F%40"]
    frames["slide"][2]["geometry"] = [[-10000, 10000], [10000, 10000]]
    crowded = judge(room, frames, record_passes=True)
    run = {"versions": versions(room), "rows": {"search": []}}
    before = {**run, "data_utc": FIRST, "report": crowded}
    after = {**run, "data_utc": NEXT, "report": emitted}
    assert compare(before, after)["fixed"] == emitted["passed"]


def test_a_deferred_request_can_time_out_and_then_succeed(tmp_path: Path) -> None:
    source = tmp_path / "park.db"
    seed(source)
    key = "search.recent/all-inspections%2Fv1%2FPA"
    night(source, tmp_path, NOW, budget=0)

    def fail(pit: str) -> list[tuple[str, int]]:
        raise TimeoutError

    failed = json.loads(night(source, tmp_path, NOW + 1, fail).read_text())
    assert key in failed["changes"]["changed"]
    empty = json.loads(night(source, tmp_path, NOW + 2, lambda pit: []).read_text())
    assert key in empty["changes"]["changed"]
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE export SET taken_utc=?", (NEXT,))
    fresh = json.loads(night(source, tmp_path, NOW + 86402, lambda pit: [("V", NOW)]).read_text())
    assert key in fresh["changes"]["fixed"]


def test_finding_to_gap_is_changed_and_a_duplicate_cannot_prove_a_fix(tmp_path: Path) -> None:
    source = tmp_path / "park.db"
    seed(source)
    first = json.loads(night(source, tmp_path, NOW, budget=0).read_text())
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET sand_cm=NULL WHERE tag='A'")
        db.execute("UPDATE landing SET sand_cm=30 WHERE tag='E'")
        db.execute("UPDATE export SET taken_utc=?", (NEXT,))
    second = json.loads(night(source, tmp_path, NOW + 1, budget=0).read_text())
    assert "pit.depth/PA" in second["changes"]["changed"]
    assert second["changes"]["fixed"] == ["pit.depth/PE"]
    second["report"]["passed"].append("pit.depth/PE")
    assert not compare(first, second)["fixed"]


def test_a_refusal_cannot_clear_a_finding(tmp_path: Path) -> None:
    source = tmp_path / "park.db"
    seed(source)
    first = json.loads(night(source, tmp_path, NOW, budget=0).read_text())
    refused = deepcopy(first)
    refused["report"] = judge(Use(PARK), {"crs": "unknown"}, record_passes=True)
    assert refused["report"]["passed"] == refused["report"]["tried"]["passed"] == []
    changes = compare(first, refused)
    assert changes["new"] == ["schema.crs@crs"]
    assert "pit.depth/PA" in changes["gone"] and not changes["fixed"]


def test_compiled_park_matches_the_saved_report(tmp_path: Path) -> None:
    source = tmp_path / "park.db"
    seed(source)
    saved = json.loads(night(source, tmp_path, NOW).read_text())
    data = tmp_path / "survey.json"
    data.write_text(json.dumps(saved["rows"]))
    command = [".venv/bin/lox", "judge", str(PARK), "--map", str(data), "--json"]
    full = subprocess.run([*command, "--record-passes"], capture_output=True)
    ordinary = subprocess.run(command, capture_output=True)
    assert full.returncode == ordinary.returncode == 4
    for rule in Use(PARK).rules:
        module = Path("target/try") / PARK / rule.file.with_suffix(".wasm").name
        saved["report"]["builds"][rule.rule.id]["module"] = core.digest(module.read_bytes())
    saved["report"]["map_digest"] = core.digest(data.read_bytes())
    assert json.loads(full.stdout) == saved["report"]
    del saved["report"]["passed"], saved["report"]["tried"]["passed"]
    assert json.loads(ordinary.stdout) == saved["report"]


@pytest.mark.parametrize(
    ("earlier", "later", "reason"),
    [
        (FIRST, "2026-06-01T17:00:00+02:00", "same time"),
        (FIRST, "2026-06-01T16:00:00+02:00", "older"),
        (FIRST, None, "missing"),
        (None, NEXT, "missing"),
        (FIRST, "unknown", "invalid"),
        (FIRST, "2026-06-01T14:01:00-01:00", ""),
    ],
)
def test_csv_requires_newer_survey_even_when_the_run_is_later(
    tmp_path: Path, earlier: str | None, later: str | None, reason: str
) -> None:
    source = tmp_path / "park.db"
    seed(source)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE export SET taken_utc=?", (earlier,))
    night(source, tmp_path, NOW, budget=0)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE export SET taken_utc=?", (later,))
        db.execute("UPDATE landing SET sand_cm=30 WHERE tag='A'")
    path = night(source, tmp_path, NOW + 86400, budget=0)
    run = json.loads(path.read_text())
    assert "pit.depth/PA" in run["report"]["passed"]
    assert run["changes"]["fixed"] == ([] if reason else ["pit.depth/PA"])
    out = io.StringIO()
    sheet(path, out)
    row = next(row for row in csv.DictReader(io.StringIO(out.getvalue())) if row["key"] == "pit.depth/PA")
    assert row["status"] == ("unconfirmed" if reason else "fixed")
    assert reason in row["reason"]


def test_gate_names_silent_rule_and_requires_a_specific_allowance(tmp_path: Path) -> None:
    source = tmp_path / "park.db"
    seed(source)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET surface='mat'")
    path = night(source, tmp_path, NOW)
    run = json.loads(path.read_text())
    assert run["required"] == ["pit.depth", "search.recent"]
    assert run["report"]["passed"] == run["report"]["findings"] == []
    assert not ready(path)
    cmd = [sys.executable, "-m", "example.nightly.gate", str(path)]
    for extra, expected in [([], 1), (["--allow-off", "search.recent"], 1), (["--allow-off", "pit.depth"], 0)]:
        result = subprocess.run([*cmd, *extra], capture_output=True, text=True)
        assert result.returncode == expected and result.stdout.strip() == ("no" if expected else "yes")
        assert "pit.depth" in result.stderr and "off" in result.stderr


def test_gate_checks_the_saved_list_even_when_a_rule_is_silent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "park.db"
    seed(source)
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE landing SET sand_cm=30")
        db.execute("UPDATE landing SET tag='B#1%23/@' WHERE tag='B'")
    path = night(source, tmp_path, NOW)
    run = json.loads(path.read_text())
    assert "pit.depth/PB%231%2523%2F%40" in run["report"]["passed"]
    assert not run["rows"]["search"] and ready(path)
    assert not ready(path, ["chute.exit"], allow_off=["chute.exit"])
    assert "chute.exit is on trial" in capsys.readouterr().err
    for state, reason in [("trial", "on trial"), (None, "set aside"), ("stopped", "broken example")]:
        changed = deepcopy(run)
        if state == "stopped":
            changed["report"]["stopped"].append({"rule": "search.recent", "why": "broken example"})
        changed["finished"]["report"]["search.recent"] = state
        path.write_text(json.dumps(changed))
        assert not ready(path, allow_off=["search.recent"])
        message = capsys.readouterr().err
        assert "search.recent" in message and reason in message
    run["report"]["passed"].remove("pit.depth/PA")
    path.write_text(json.dumps(run))
    assert not ready(path, allow_off=["pit.depth"])
    assert "pit.depth/PA" in capsys.readouterr().err
