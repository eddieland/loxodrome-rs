"""Generate disjoint neighbourhoods, verify the decisions and measure both evaluators."""

import csv
import json
import subprocess
import sys
from collections import defaultdict
from itertools import cycle
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import Any

from plain import Plain, Result, Row

BUILD = Path("target/try")
LAYOUT = BUILD / "schema.json"
TIMER = Path("../../target/release/census-timer")
LINKS = {
    kind["name"]: {p["name"] for p in kind["properties"] if p["link"]}
    for kind in json.loads(LAYOUT.read_text())["kinds"]
}


def _add(rows: dict[str, list[Row]], tile: int, example: Row) -> Result:
    prefix = f"t{tile}_"
    for thing in example["things"]:
        table = thing["kind"]
        row = {"id": prefix + thing["id"], **thing["values"]}
        for k in LINKS[table] & row.keys():
            val = row[k]
            if val is not None:
                row[k] = [prefix + i for i in val] if isinstance(val, list) else prefix + val
        if "node" in row:
            row["node"] += tile * 100
        # Distinct display anchors. Use local Cartesian survey coordinates inside each tile.
        if thing["at"]:
            row["at"] = [
                [round(y * 9000) + tile // 500 * 200000, round(x * 9000) + tile % 500 * 200000] for x, y in thing["at"]
            ]
        rows[table].append(row)
    return {"/".join(prefix + s for s in e["on"].split("/")): e.get("value") for e in example["expect"]}


def make_map(examples: list[Row], size: int) -> tuple[dict[str, list[Row]], Result]:
    """Repeat G, B and a nontrivial complete case. Finish with at most one partial tile of spare survey points."""
    rows: dict[str, list[Row]] = defaultdict(list)
    expected: Result = {}
    remaining = size
    for i, example in enumerate(cycle(examples)):
        if len(example["things"]) > remaining:
            break
        expected.update(_add(rows, i, example))
        remaining -= len(example["things"])
    for k in range(remaining):
        rows["vertex"].append({"id": f"spare{k}", "x_m": k, "y_m": 0})
    assert sum(map(len, rows.values())) == size
    return rows, expected


def check(name: str, description: Row) -> None:
    """Independently check every native example including missing inputs."""
    rule = description["rule"]
    for i, example in enumerate(description["examples"]):
        rows: dict[str, list[Row]] = defaultdict(list)
        expected = _add(rows, 0, example)
        actual = Plain(rows).run(name, rule["kind"], rule["link"])
        assert actual == expected, (name, i, example["name"], actual, expected)


def _engine(name: str, rows: dict[str, list[Row]]) -> tuple[list[int], Result]:
    path = BUILD / "synthetic.json"
    path.write_text(json.dumps(rows, separators=(",", ":")))
    cmd = [TIMER, LAYOUT, BUILD / f"{name}.wasm", path]
    output = subprocess.check_output(cmd, text=True).splitlines()
    report = json.loads(output[-1])
    assert not report["not_in_data"], report["not_in_data"]
    results: Result = {item["key"].split("/", 1)[1]: item["measured"] for item in report["findings"]}
    for gap in report["gaps"]:
        results[gap["subject"]] = None
    assert len(results) == len(report["findings"]) + len(report["gaps"])
    return list(map(int, output[:3])), results


def measure(name: str, description: Row, size: int) -> list[Any]:
    """One warm-up and three timed full evaluations on each side."""
    rule = description["rule"]
    examples = description["examples"]
    # Select a complete awkward case in addition to G and B.
    third = {
        "od06": 5,
        "id09": 5,
        "od08": 6,
        "at14": 5,
        "jo08": 4,
        "kr08": 3,
        "qg09": 7,
        "os05": 3,
        "au03": 4,
        "oi05": 6,
        "od27": 6,
        "ll10": 5,
        "os21": 4,
        "qg18": 4,
        "qg17": 6,
        "qg16": 3,
        "os01": 4,
        "kr01": 4,
    }.get(name, 3)
    if any("reason" in e for e in examples[third]["expect"]):
        third = 4
    rows, expected = make_map([examples[0], examples[1], examples[third]], size)
    kind, link = rule["kind"], rule["link"]
    subjects = sum(len(row[link]) if link else 1 for row in rows[kind])
    data = Plain(rows)
    assert data.run(name, kind, link) == expected, (name, size, "plain")
    plain = []
    for _ in range(3):
        start = perf_counter_ns()
        answers = data.run(name, kind, link)
        plain.append(perf_counter_ns() - start)
        assert answers == expected
        del answers
    native, actual = _engine(name, rows)
    if actual != expected:
        raise AssertionError((name, size, len(actual), len(expected), next(iter(actual.items() ^ expected.items()))))
    return [
        name.upper(),
        size,
        subjects,
        len(expected),
        third + 1,
        round(median(native) / 1e6, 4),
        round(median(plain) / 1e6, 4),
        *native,
        *plain,
    ]


def main() -> None:
    """Use --check to run only the reference tests or --small for a smoke test."""
    args = sys.argv[1:]
    names = [a for a in args if not a.startswith("-")] or sorted(p.stem for p in Path("rules").glob("*.py"))
    descriptions = {name: json.loads((BUILD / f"{name}.json").read_text()) for name in names}
    for name, data in descriptions.items():
        check(name, data)
    print(f"Checked {sum(len(data['examples']) for data in descriptions.values())} examples", file=sys.stderr)
    if "--check" in args:
        return
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "rule",
            "records",
            "judgments",
            "findings",
            "third_example",
            "engine_ms",
            "plain_ms",
            "engine_ns_1",
            "engine_ns_2",
            "engine_ns_3",
            "plain_ns_1",
            "plain_ns_2",
            "plain_ns_3",
        ]
    )
    for name, data in descriptions.items():
        for size in [1000] if "--small" in args else [1000, 10000, 100000]:
            writer.writerow(measure(name, data, size))
            sys.stdout.flush()


if __name__ == "__main__":
    main()
