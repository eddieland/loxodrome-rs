"""Compare the answers of this checkout with those of the last release, where tests/same_answers.py does not look.

    make since-release

It takes the last stable release from PyPI with uv. Both judge the Python rules of tests/park on the same random maps:
whole, after live edits, without some facts, in a kept run, and from Arrow tables longer than one block.
It takes about 55 seconds on four cores once the checkout is built.

* `differs` means that the two answers are not the same, byte for byte. If nobody meant that, find the commit and
  repair it. If it was meant, say so in docs/rule-changes.md and add it to EXPECTED below.
* `failed` means that this checkout contradicts itself, and it says whether the release does so too. A live edit
  gives other answers than a fresh judgement, a kept run replays to another answer, or a key that failed passes or
  goes unnamed without some facts, where its rule should have a gap.

The exit code is 1 if anything failed or differs without being expected.
"""

import argparse
import contextlib
import json
import random
import re
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from copy import deepcopy
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import Any

import loxodrome

ROOT = Path(__file__).resolve().parent.parent
TURN, POLE = 180_000_000_000, 90_000_000_000
HOMES = [
    (0, 0),
    (-TURN, 0),
    (TURN - 7, 10_000_000_000),
    (0, POLE),
    (77_000_000_000, -89_000_000_000),
    (5, 48_000_000_000),
]
# Nanodegrees. A metre is about 9000 of them at the equator, so many distances tie or nearly tie.
STEPS = [0, 1, 2, 4491, 4492, 8983, 8984, 13474, 17966, 26949]
KEPT = ["slide.gap", "frame.posts", "post.near", "chute.band"]
SHOWN = 5
# The differences from a release that were meant. Each has the kind of line, the text in it that may differ, and the
# reason. The rest of the line still has to be the same. An entry counts only against its own release.
EXPECTED = {
    "0.2.0": [
        ("edit", r'"about": "[^"]*", "cause": "schema.missing_target/', "a gap names the first missing link"),
        ("arrow", r"row \d+: (longitude|latitude) outside .*", "a refusal names a row of the first bad block"),
    ],
}
Rows = dict[str, Any]


def random_map(r: random.Random) -> Rows:
    home = r.choice(HOMES)

    def at() -> list[int]:
        x, y = (r.choice(STEPS) * r.choice([1, -1]) for _ in "xy")
        lat = home[1] + y
        return [(home[0] + x + TURN) % (2 * TURN) - TURN, 2 * POLE - lat if lat > POLE else lat]

    def some(row: Rows, **more: list[Any]) -> Rows:
        """Each field may be absent, which is unknown, or null."""
        return row | {k: r.choice(v) for k, v in more.items() if r.random() < 0.8}

    posts = [
        some({"id": f"P{i}", "geometry": at()}, age_group=["all", "toddlers", None]) for i in range(r.randrange(7))
    ]
    names = [p["id"] for p in posts] + ["gone", "N0"] * (r.random() < 0.3)
    frames = {
        kind: [
            some(
                {"id": f"{kind[0].upper()}{i}", "geometry": [at() for _ in range(r.choice([2, 2, 3, 5]))]},
                posts=[r.sample(names, r.randrange(min(4, len(names) + 1)))],
                corner=[None],
                age_group=["all", "toddlers", None],
            )
            for i in range(r.randrange(4))
        ]
        for kind in ["slide", "net"]
    }
    pits = [
        some(
            {"id": f"T{i}", "geometry": {"shell": [at() for _ in range(r.choice([3, 4, 4, 5]))]}},
            depth=[0, 299, 300, 301, None],
        )
        for i in range(r.randrange(3))
    ]
    chutes = [
        some(
            {
                "id": f"C{i}",
                "geometry": [[*at(), r.choice([0, 300, 1999, 2000, 2001, None])] for _ in range(r.choice([2, 3]))],
            },
            into=["T0", "T1", "gone"],
            is_wet=[True, False],
            staffed=[True, False],
            has_rail=[True, False],
        )
        for i in range(r.randrange(3))
    ]
    units = {"pit": {"depth": "mm"}}
    return {"crs": "OGC:CRS84", "units": units, "post": posts, **frames, "walk": [], "pit": pits, "chute": chutes}


def things(rows: Rows) -> list[tuple[str, int, Rows]]:
    return [(k, i, row) for k, v in rows.items() if isinstance(v, list) for i, row in enumerate(v)]


def hide(r: random.Random, rows: Rows) -> Rows:
    """Take one to three facts away and change none."""
    rows = deepcopy(rows)
    for _ in range(r.choice([1, 1, 2, 3])):
        if not (left := things(rows)):
            break
        kind, _, row = r.choice(left)
        how = r.choice(["field", "field", "refused", "height", "table"])
        if how == "field" and len(row) > 1:
            del row[r.choice([k for k in row if k != "id"])]
        if how == "refused":
            row["geometry"] = [1]
        if how == "height" and kind == "chute" and len(row.get("geometry", [])) > 1:
            r.choice(row["geometry"])[2:] = [None]
        if how == "table":
            del rows[kind]
    return rows


def edit(r: random.Random, rows: Rows) -> tuple[Rows, Rows]:
    """A live edit, and the rows after it."""
    rows, change = deepcopy(rows), {"crs": rows["crs"], "units": rows["units"]}
    if not (left := things(rows)):
        return change, rows
    kind, i, row = r.choice(left)
    if r.random() < 0.4:
        del rows[kind][i]
        return change | {"removed": [row["id"]]}, rows
    other = next((x for k, _, x in things(random_map(r)) if k == kind), row)
    rows[kind][i] = other | {"id": row["id"]}
    return change | {kind: [rows[kind][i]]}, rows


def let_go(finding: Rows, rows: Rows, out: Any) -> bool:
    """Whether a finding passes or goes unnamed on fewer facts, though its things are still on the map."""
    key, rule, subjects = finding["key"], finding["rule"], set(finding["subjects"])
    if key in out.passed:
        return True
    unknown = {s for g in out.gaps if g["rule"] == rule for s in g["subjects"]}
    absent = {name for names in out.missing_tables.values() for name in names}
    here = {row["id"] for _, _, row in things(rows) if row.get("geometry", [1]) != [1]}
    return (
        key not in {f["key"] for f in out.findings}
        and rule not in absent
        and not subjects & unknown
        and subjects <= here
    )


def side(count: int) -> None:
    """Answer everything with the loxodrome of this Python, one line each."""
    pa = import_module("pyarrow")  # Only the environment of make since-release has it.
    from loxodrome.ext.tables import Table, open_map
    from loxodrome.rules import core, load
    from loxodrome.rules.errors import SchemaError
    from loxodrome.rules.run import Judge, Live, Map

    use = load.Use(ROOT / "tests/park")
    rules = [rule for rule in use.rules if not rule.refused]
    judges = [Judge(use.schema, rule) for rule in rules]

    def tell(name: str, said: object) -> None:
        print(name, json.dumps(said, default=str), sep="\t")

    print(version("loxodrome"))
    tell("0 rules", [rule.rule.id for rule in rules])

    def verdicts(out: Any) -> list[Any]:
        found = [
            {k: f.get(k) for k in ["key", "measured", "at"]} for f in out.findings if not f["key"].startswith("schema.")
        ]
        parts = [*found, *out.gaps, *(out.skipped or [])]
        return [sorted(parts, key=lambda x: (x["key"], json.dumps(x, sort_keys=True))), sorted(out.passed or [])]

    def judge(rows: Rows) -> Any:
        with contextlib.closing(Map.of_rows(use.schema, rows)) as on:
            outs = [j.all(record_passes=True, record_skips=True) for j in judges]
            whole = deepcopy([on.findings, *(vars(out) for out in outs)])
        for out in outs[1:]:
            outs[0].add(out)
        return whole, outs[0]

    modules: list[tuple[str, bytes, str | None, str]] = []
    with tempfile.TemporaryDirectory() as tmp:
        for rule in rules:
            if rule.rule.id in KEPT:
                about, wasm = Path(tmp, "rule.json"), Path(tmp, "rule.wasm")
                about.write_text(rule.said(use.schema))
                args = ["--kinds", use.schema.module.__name__, str(rule.file), str(about), str(wasm), str(rule.times)]
                assert core.command("compile", args) == 0
                modules.append((rule.rule.id, wasm.read_bytes(), None, ""))
    for n in range(count):
        r = random.Random(n)
        rows = random_map(r)
        whole, out = judge(rows)
        tell(f"{n} whole", whole)
        for i in range(3):
            fewer = hide(r, rows)
            less, part = judge(fewer)
            tell(f"{n} hidden {i}", less)
            if lost := [f["key"] for f in out.findings if let_go(f, fewer, part)]:
                tell(f"{n} hidden {i} check", f"failed before, and no longer without some facts: {lost}")
        run = core.Kept.capture(use.schema.layout, "", "", True, modules, json.dumps(rows), skips=True)
        tell(f"{n} kept", run.output(False))
        same, text, *_ = run.replay()
        if not same:
            tell(f"{n} kept check", text.split(". ")[0])
        with contextlib.closing(Map.of_rows(use.schema, rows)) as on:
            live = Live(on, rules, record_passes=True, record_skips=True)
            for i in range(4):
                change, rows = edit(r, rows)
                live.change(change)
                said = verdicts(live.outcome())
                tell(f"{n} edit {i}", said)
                if said != verdicts(judge(rows)[1]):
                    tell(f"{n} edit {i} check", "the live answers are not those of a fresh judgement")
                on.use()
            for j in live.judges:
                j.close()
    for n in range(max(1, count // 10)):
        r = random.Random(n)
        spots = [[i % 90 * 1e-5, i // 90 * 1e-5] for i in range(8193 + r.randrange(9000))]
        for _ in range(n % 5):
            r.choice(spots)[r.randrange(2)] = r.choice([181.0, 91.0, float("nan")])
        cells = pa.array([struct.pack("<BIdd", 1, 1, *p) for p in spots])
        cuts = sorted(r.sample(range(len(spots)), 20))
        chunks = [cells.slice(a, b - a) for a, b in zip([0, *cuts], [*cuts, len(spots)])]
        table = pa.table({"id": pa.array([f"P{i}" for i in range(len(spots))]), "geometry": pa.chunked_array(chunks)})
        for recover in [False, True]:
            try:
                with contextlib.closing(
                    open_map(use.schema, recover=recover, post=Table(table, crs="OGC:CRS84"))
                ) as on:
                    near = next(j for j in judges if j.rule.rule.id == "post.near")
                    tell(f"{n} arrow {recover}", [on.findings, vars(near.all())])
            except SchemaError as wrong:
                tell(f"{n} arrow {recover}", str(wrong))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--maps", type=int, default=200)
    args = parser.parse_args()
    if not Path(loxodrome.__file__ or "").is_relative_to(ROOT):
        sys.exit("This Python has another loxodrome than the checkout. Run make since-release.")
    here = f"{sys.version_info.major}.{sys.version_info.minor}"
    uv = ["uv", "run", "-q", "--isolated", "--no-project", "--python", here, "--refresh-package", "loxodrome"]
    sides = [[*uv, "--with", "loxodrome[arrow]", "python"], [sys.executable]]
    with tempfile.TemporaryDirectory() as tmp:
        files = [Path(tmp, name) for name in ["release", "checkout"]]
        runs = []
        for python, file in zip(sides, files):
            with file.open("w") as out:
                command = [*python, "-B", "-c", f"from tests.since_release import side; side({args.maps})"]
                runs.append(subprocess.Popen(command, stdout=out, cwd=ROOT))
        if any([run.wait() for run in runs]):
            return 2
        texts = [file.read_text().splitlines() for file in files]
    release = texts[0][0]
    print(f"Release {release} from PyPI and this checkout")
    old, new = (dict(line.split("\t", 1) for line in lines[1:]) for lines in texts)
    count: Counter[str] = Counter()
    expected = EXPECTED.get(release, [])

    def show(what: str, text: str) -> None:
        count[what] += 1
        if count[what] <= SHOWN:
            print(f"{what}: {text}")

    for name in old | new:
        kind = name.split()[1]
        a, b = old.get(name, ""), new.get(name, "")
        if name.endswith("check"):
            if b:
                show("failed", f"{name}: {b} ({f'{release} too' if a else f'not in {release}'})")
            continue
        count[f"{kind} compared"] += 1
        if a == b:
            continue
        for what, varies, why in expected:
            if what == kind and re.sub(varies, "", a) == re.sub(varies, "", b):
                count[f"{kind} differs as expected, {why}"] += 1
                break
        else:
            at = max(0, next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), 0) - 80)
            show("differs", f"{name}\n  release:  {a[at : at + 240]}\n  checkout: {b[at : at + 240]}")
    print(*(f"{v} {k}" for k, v in sorted(count.items())), sep="\n")
    if bad := count["failed"] + count["differs"]:
        print("What `failed` and `differs` mean, and what to do, stands at the top of tests/since_release.py.")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
