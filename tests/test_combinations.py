"""Exhaust every completion of three flags. No engine calls in the reference verdict."""

import json
import sys
from contextlib import closing
from copy import copy
from itertools import product
from pathlib import Path
from random import Random
from typing import Any

from loxodrome.rules import Measured, core
from loxodrome.rules.pieces import Pieces
from loxodrome.rules.run import Judge, Map

from example.judge import Lists
from tests.park.kinds import Chute
from tests.test_numbers import RULE, USE

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

Record = dict[str, Any]
FLAGS = ("staffed", "has_rail", "is_wet")
LIMITS = ("max_start_mm", "max_end_mm")
LEVELS = ("info", "warning", "error")
CUTS = [[800000, 1600000], []]


def rides() -> Record:
    rng = Random(3701)
    rows = []
    choices = product([None, False, True], repeat=3)
    for i, (corner, flags) in enumerate(product([None, "outer", "inner"], choices)):
        x = i * 30000
        start, end = (2000, 300) if i == 0 else (rng.randrange(1900, 2101), rng.randrange(200, 401))
        rows.append(
            {
                "id": f"ride{i:02}",
                "geometry": [[x, 0, start], [x + 20000, 0, end]],
                "corner": corner,
                **{name: flag for name, flag in zip(FLAGS, flags, strict=True) if flag is not None},
            }
        )
    return {
        "crs": "OGC:CRS84",
        "corner": [{"id": "outer", "part_of": None}, {"id": "inner", "part_of": "outer"}],
        "chute": rows,
    }


def settings() -> list[str]:
    """Two counterexamples first, then overlapping alternatives and nested places."""
    rng = Random(781)
    base = Path("tests/park/rules/chute_run.toml").read_text()
    line = next(line for line in base.splitlines() if line.startswith("except"))

    def file(*exceptions: str) -> str:
        return base.replace(line, "except = [" + ", ".join("{" + one + "}" for one in exceptions) + "]")

    files = [
        file(
            "where={staffed=true}, max_start_mm=1900, max_end_mm=350, severity='info'",
            "where={staffed=false}, max_start_mm=2100, max_end_mm=250, severity='error'",
        ),
        file("where={staffed=true}, severity='info'", "where={has_rail=true}, max_end_mm=250"),
    ]
    for _ in range(32):
        a, b, c = rng.sample(FLAGS, 3)
        x, y, z = (rng.choice(["true", "false"]) for _ in FLAGS)
        selectors = [
            f"any=[{{{a}={x}}},{{{b}={y},{c}={z}}}]",
            f"where={{{a}={x},{b}={y}}}",
            f"where={{{a}={x},{b}={y},{c}={z}}}",
            "where={corner='outer'}",
            f"any=[{{corner='inner'}},{{{c}={z}}}]",
            f"where={{corner='inner',{a}={x}}}",
        ]
        rng.shuffle(selectors)
        exceptions = []
        for selector in selectors:
            start = f"max_start_mm={rng.randrange(1850, 2151, 50)}"
            end = f"max_end_mm={rng.randrange(150, 451, 50)}"
            level = f"severity='{rng.choice(LEVELS)}'"
            changes = rng.sample([start, end, level, "off=false"], rng.randint(1, 4))
            if rng.randrange(8) == 0:
                changes = ["off=true"]
            exceptions.append(", ".join([selector, *changes]))
        files.append(file(*exceptions))
    return files


def completed(rule: Record, row: Record, flags: Record) -> dict[str, tuple[int, str]]:
    """Evaluate an ordinary fully known ride. Rank by corner depth, then a mask of named flags."""
    corners = {None: 0, "outer": 1, "inner": 2}
    settings = dict(rule, max_end_mm=rule["numbers"]["max_end_mm"]["value"])
    matches = []
    for i, exception in enumerate(rule["except"]):
        for place in exception["any"] if "any" in exception else [exception["where"]]:
            depth = corners[place.get("corner")]
            if depth > corners[row["corner"]] or any(place[k] != v for k, v in flags.items() if k in place):
                continue
            rank = depth * 8 + sum(bit for bit, k in zip((4, 2, 1), FLAGS, strict=True) if k in place)
            matches.append((rank, i))
    for _, index in sorted(matches):
        settings.update(rule["except"][index])
    if settings.get("off"):
        return {}
    return {
        name: (settings[name], settings["severity"])
        for name, height in zip(LIMITS, (v[2] for v in row["geometry"]), strict=True)
        if height > settings[name]
    }


def expected(rule: Record, row: Record) -> tuple[Any, ...]:
    unknown = [flag for flag in FLAGS if flag not in row]
    results = {}
    for bits in product([False, True], repeat=len(unknown)):
        flags = {**{k: row[k] for k in FLAGS if k in row}, **dict(zip(unknown, bits, strict=True))}
        results[bits] = completed(rule, row, flags)
    if not any(results.values()):
        return ("pass",)
    if not all(results.values()):
        for i, flag in enumerate(unknown):
            for bits, broken in results.items():
                flip = (*bits[:i], not bits[i], *bits[i + 1 :])
                if bool(broken) != bool(results[flip]):
                    return ("missing_value", flag)
        raise AssertionError("Some pair of completions differing by one flag must disagree")
    possible = [k for k in LIMITS if any(k in result for result in results.values())]
    certain = [k for k in LIMITS if all(k in result for result in results.values())]
    name = (certain or possible)[0]
    threshold = max(result[name][0] for result in results.values() if name in result)
    severity = max((level for result in results.values() for _, level in result.values()), key=LEVELS.index)
    return (
        name,
        threshold,
        bool(certain),
        [k for k in possible if k != name],
        severity,
        row["geometry"][LIMITS.index(name)][2],
    )


def compare(rows: Record, file: str, report: Record) -> None:
    rule = tomllib.loads(file)
    actual: dict[str, tuple[Any, ...]] = {}
    for item in report["findings"] + report["gaps"]:
        [ride] = item["subjects"]
        assert ride not in actual
        if "reason" in item:
            actual[ride] = (item["reason"], item["about"])
        else:
            limit = item["limit"]
            actual[ride] = (
                limit["name"],
                limit["value"],
                limit["certain"],
                limit["alternatives"],
                item["severity"],
                item["measured"],
            )
    for row in rows["chute"]:
        assert actual.pop(row["id"], ("pass",)) == expected(rule, row), (file, row)
    assert not actual


def reviews() -> Record:
    rows = rides()
    counted = copy(RULE)
    calls = []

    def measure(chute: Chute) -> Measured:
        calls.append(chute.id)
        return RULE.judge(chute)

    counted.judge = measure
    cases = []
    with closing(Map.of_rows(USE.schema, rows)) as data, closing(Judge(USE.schema, counted)) as saved:
        saved.remember()

        def run(judge: Judge, file: str) -> Record:
            judge.lay(file=file)
            out = Lists()
            out.out.add(judge.all())
            assert not judge.notes()
            assert not data.findings
            return {**out.said(), "problems": [], "tried": Lists().said(), "notes": []}

        for file in settings():
            with closing(Judge(USE.schema, RULE)) as fresh:
                report = run(fresh, file)
            compare(rows, file, report)
            assert run(saved, file) == report
            assert len(calls) == len(rows["chute"])
            cases.append({"file": file, "report": report})
    return {"data": json.dumps(rows), "cuts": CUTS, "cases": cases}


def test_every_flag_completion_and_every_edit() -> None:
    cases = reviews()["cases"]
    # With no known flags, 2000/300 fails for opposite reasons. After the
    # edit only the rail can change pass to fail, even though staffing comes first.
    first = cases[0]["report"]["findings"][0]
    assert (first["subjects"], first["severity"]) == (["ride00"], "error")
    assert first["limit"] == {
        "name": "max_start_mm",
        "certain": False,
        "alternatives": ["max_end_mm"],
        "where": {"staffed": "true"},
        "value": 1900,
    }
    gap = cases[1]["report"]["gaps"][0]
    assert (gap["subjects"], gap["reason"], gap["about"]) == (["ride00"], "missing_value", "has_rail")


if __name__ == "__main__":
    samples = reviews()
    schema = Path("target/park.json").read_text()
    for language in ("py", "rs", "ts"):
        module = Path(f"target/chute_run.{language}.wasm").read_bytes()
        builds = {"chute.run": {"version": RULE.rule.version, "module": core.digest(module)}}
        for case in samples["cases"]:
            worker = Pieces(schema, [module], files={"chute.run": case["file"]})
            cut = worker.cut(samples["data"], CUTS)
            plan = cut["plan"]
            assert len(plan["pieces"]) > 1
            replies = [worker.work(m, rows) for m, rows in zip(plan["pieces"], cut["rows"], strict=True)]
            assert worker.join(plan, reversed(replies))["report"] == {**case["report"], "builds": builds}
    print(json.dumps(samples))
