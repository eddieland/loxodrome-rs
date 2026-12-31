"""Replay edits against freshly opened park maps. Run python -m bench.incremental_walk."""

import argparse
from collections import Counter
from contextlib import ExitStack, closing
from pathlib import Path
from random import Random
from typing import Any

from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Live, Map, Outcome

from bench.incremental import CRS, RULES

Row = dict[str, Any]


def walk(steps: int, seed: int, *, record: bool = True) -> None:
    """Keep the order of incoming links. Reinserting a removed row appends it."""
    park = Use(Path("tests/park"))
    rules = [park.rule(name) for name in (*RULES, "post.entries", "post.pair", "post.tether")]
    pick = Random(seed)
    counts: Counter[str] = Counter()

    def draw(kind: str, name: str) -> Row:
        x, y = (pick.randrange(12) * 9000 for _ in range(2))
        row: Row = {"id": name, "geometry": [x, y]}
        if pick.randrange(5):
            row["age_group"] = pick.choice([None, "all", "toddlers"])
        if kind != "post":
            row["geometry"] = [[x, y], [x + pick.choice([-9000, 9000]), y + 9000]]
            # Only the single net can point at an absent post. Its schema
            # finding then has the same source ordinal in both inputs.
            targets = 64 if kind == "net" else 40
            row["posts"] = [f"P{pick.randrange(targets)}" for _ in range(pick.randrange(4))]
        return row

    tables = {
        kind: {name: draw(kind, name) for name in names}
        for kind, names in {
            "post": [f"P{i}" for i in range(48)],
            "slide": [f"S{i}" for i in range(6)],
            "net": ["N"],
        }.items()
    }

    def snapshot() -> Row:
        return {"crs": CRS, **{kind: list(rows.values()) for kind, rows in tables.items()}}

    ids = [("post", f"P{i}") for i in range(64)] + [("slide", f"S{i}") for i in range(10)] + [("net", "N")]
    with ExitStack() as stack:
        on = stack.enter_context(closing(Map.of_rows(park.schema, snapshot())))
        live = Live(on, rules, record_passes=record, record_skips=record)
        for judge in live.judges:
            stack.callback(judge.close)
        for step in range(steps):
            edit: Row = {"crs": CRS, "removed": []}
            for kind, name in pick.sample(ids, pick.choice([1, 1, 2, 4])):
                table = tables[kind]
                if name in table and (kind != "post" or int(name[1:]) >= 40) and pick.randrange(3) == 0:
                    del table[name]
                    edit["removed"].append(name)
                    counts["deleted"] += 1
                else:
                    counts["replaced" if name in table else "new"] += 1
                    row = draw(kind, name)
                    if name in table and table[name]["geometry"] != row["geometry"]:
                        counts["moved"] += 1
                    if row.get("posts"):
                        counts["linked"] += 1
                    table[name] = row
                    edit.setdefault(kind, []).append(row)

            live.change(edit)
            got = live.outcome()
            with closing(Map.of_rows(park.schema, snapshot())) as fresh:
                whole = Outcome()
                whole.findings.extend(fresh.findings)
                for rule in rules:
                    with closing(Judge(park.schema, rule)) as judge:
                        whole.add(judge.all(record_passes=record, record_skips=record))
                for key, value in vars(whole.sorted()).items():
                    if getattr(got, key) != value:
                        raise AssertionError((seed, step, edit, key, getattr(got, key), value))
            counts["steps"] += 1
    print(seed, dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", type=int, nargs="?", default=4096)
    parser.add_argument("seed", type=int, nargs="?", default=42)
    parser.add_argument("--record", action=argparse.BooleanOptionalAction, default=True, help="keep passes and skips")
    args = parser.parse_args()
    walk(args.steps, args.seed, record=args.record)
