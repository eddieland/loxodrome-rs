"""Compare the answers of this checkout with those of the last release, where tests/same_answers.py does not look.

    make since-release
    make since-release first=1000   # Other maps, from this seed on.

It takes the last stable release from PyPI with uv. Both judge the Python rules of tests/park on the same random maps:
whole, in a kept run, after live edits, and from Arrow tables longer than one block.
It takes about a minute on four cores once the checkout is built.

* `differs` means that the two answers are not the same, byte for byte. If nobody meant that, find the commit and
  repair it. If it was meant, say so in docs/rule-changes.md and add it to EXPECTED below.
* `failed` means that this checkout contradicts itself. A live edit gives other answers than a fresh judgement, a
  kept run replays to another answer, or a refusal names a row that is not bad or not in the first bad block.
  What the release does too comes last.

A rule that the release cannot read is left out on both sides, by name. A fault in the measurements of the park is not
seen, because both sides load the same module. The exit code is 1 if anything failed or differs without being expected.
"""

import argparse
import contextlib
import json
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from copy import deepcopy
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import Any

import loxodrome

ROOT = Path(__file__).resolve().parent.parent
PARK = Path("tests/park")
TURN, POLE = 180_000_000_000, 90_000_000_000
HOMES = [(0, 0), (-TURN, 0), (TURN - 7, 10**10), (0, POLE), (77_000_000_000, 1000 - POLE), (5, 48_000_000_000)]
FAR = [30 * 10**9, 30 * 10**9]
# Nanodegrees. A metre is about 9000 of them at the equator, so many distances tie or nearly tie.
STEPS = [0, 1, 2, 4491, 4492, 8983, 8984, 13474, 17966, 26949]
KEPT = ["slide.gap", "frame.posts", "post.near", "chute.band", "chute.ends", "chute.grade", "walk.pace"]
# Rows of an Arrow table that open_map reads at a time.
BLOCK = 8192
SHOWN = 5
# The differences from a release that were meant. Each has the kind of line, the text in it that may differ, and the
# reason. The rest of the line still has to be the same. An entry counts only against its own release.
OUTSIDE = r"row (\d+): (longitude|latitude) outside \[-\d+, \d+\] or missing"
EXPECTED = {
    "0.2.0": [
        ("edit", r'"about": "[^"]*", "cause": "schema.missing_target/', "a gap names the first missing link"),
        ("arrow", OUTSIDE, "a refusal names a row of the first bad block"),
    ],
}
Rows = dict[str, Any]


def random_map(r: random.Random, home: tuple[int, int]) -> Rows:
    doubt = r.choice([0, 0.2])  # Half of the maps say everything.

    def at() -> list[int]:
        x, y = (r.choice(STEPS) * r.choice([1, -1]) for _ in "xy")
        # A place beyond a pole comes back, and a pole has longitude 0.
        lat = max(-2 * POLE - home[1] - y, min(2 * POLE - home[1] - y, home[1] + y))
        return [0 if abs(lat) == POLE else (home[0] + x + TURN) % (2 * TURN) - TURN, lat]

    def line(*heights: int | None) -> Callable[[], Any]:
        return lambda: [at() + ([r.choice(heights)] if heights else []) for _ in range(r.choice([2, 2, 3, 5]))]

    def one(*values: Any) -> Callable[[], Any]:
        return lambda: r.choice(values)

    lost = one("gone", "gone", "N0")

    def links(kind: str, least: int, most: int) -> Callable[[], Any]:
        """Ids with repeats. In doubt some are on no map or belong to another kind."""
        known = one(*(name(kind, i) for i in range(3)))
        return lambda: [
            (lost if r.random() < doubt else known)() for _ in range(r.randrange(0 if doubt else least, most))
        ]

    def name(kind: str, i: int) -> str:
        return f"{kind}{i}" + "/@%" * (i == 1)

    def rows(kind: str, most: int, drawn: Callable[[], Any] | None, **fields: Callable[[], Any]) -> list[Rows]:
        """In doubt a field is absent, which is unknown. Otherwise each link above has its row."""
        least = 0 if doubt else 3
        return [
            {"id": name(kind, i)}
            | ({"geometry": drawn()} if drawn else {})
            | {k: pick() for k, pick in fields.items() if r.random() >= doubt}
            for i in range(r.randrange(least, most))
        ]

    corners = ["old", "new", "newest"]
    ages = one("all", "toddlers", None)
    frame = {"posts": links("P", 0, 4), "corner": one(None, None, *corners), "age_group": ages}
    flag, kerb = one(True, False), one("K0", "K1/@%", "K2")
    tables = {
        "corner": [{"id": k, "part_of": of} for k, of in zip(corners, [None, *corners])],
        "post": rows("P", 7, at, age_group=ages),
        "slide": rows("S", 4, line(), **frame),
        "net": rows("N", 4, line(), **frame, tested_with=one(49, 50, 79, 80, 199, 200)),
        "pit": rows("T", 4, lambda: {"shell": [at() for _ in range(r.choice([3, 4, 5]))]}, depth=one(299, 300, None)),
        "chute": rows(
            "C",
            4,
            line(0, 300, 1999, 2000, 2001, None),
            into=one("T0", "T2"),
            is_wet=flag,
            staffed=flag,
            has_rail=flag,
        ),
        "kerb": rows("K", 4, line(0, None)),
        "walk": rows(
            "W",
            5,
            line(),
            pace=one(4, 5, 6, 100, 101),
            beside=links("W", 0, 4),
            left=kerb,
            right=kerb,
            kerb=links("K", 1, 3),
        ),
        "permit": rows("Q", 4, None, signed=flag),
    }
    if r.random() < doubt:
        del tables[r.choice(list(tables))]
    for _, row in things(tables):
        if "geometry" in row and r.random() < doubt / 3:
            row["geometry"] = [1]
    tables.get("post", []).append({"id": "far", "geometry": FAR})
    return {"crs": "OGC:CRS84", "units": {"pit": {"depth": "mm"}, "net": {"tested_with": "kg"}}, **tables}


def things(rows: Rows) -> list[tuple[str, Rows]]:
    return [(k, row) for k, v in rows.items() if isinstance(v, list) for row in v]


def edit(r: random.Random, home: tuple[int, int], rows: Rows, refused: set[str], turn: int) -> tuple[Rows, Rows]:
    """A live edit, and the rows after it. A row that was refused goes last when it is given again."""
    rows, change = deepcopy(rows), {"crs": rows["crs"], "units": rows["units"]}
    if turn == 0:  # The far post comes into reach of rows that never read it.
        near = {"id": "far", "geometry": list(home), "age_group": "all"}
        posts = [near if row["id"] == "far" else row for row in rows.get("post", [near])]
        return change | {"post": [near]}, rows | {"post": posts}
    if turn == 1:  # Only the links of a new slide reach the post.
        new = {"id": "late", "geometry": [FAR, [FAR[0], FAR[1] + 9000]], "posts": ["P0", "P0"], "corner": None}
        return change | {"slide": [new]}, rows | {"slide": [*rows.get("slide", []), new]}
    gone = r.random() < 0.3
    left = [x for x in things(rows) if not gone or x[0] in ["post", "kerb", "walk"]]
    if not left:
        return change, rows
    kind, row = r.choice([x for x in left if not gone and x[1]["id"] in refused] or left)
    i = rows[kind].index(row)
    del rows[kind][i]
    # Alone in its edit, a row that others name is the only reason to judge them again.
    if gone:
        return change | {"removed": [row["id"]]}, rows
    other = next((x for k, x in things(random_map(r, home)) if k == kind), row) | {"id": row["id"]}
    rows[kind].insert(len(rows[kind]) if row["id"] in refused else i, other)
    return change | {kind: [other]}, rows


def long_table(r: random.Random, n: int) -> tuple[str, Any, dict[int, str]]:
    """Posts, chutes with heights or pits in many chunks, as WKB or GeoArrow, and the bad axis of each bad row."""
    pa = import_module("pyarrow")  # Only the environment of make since-release has it.
    deep, form = n % 3, ["wkb", "struct", "list"][n // 3 % 3]
    kind, shape = [("post", "point"), ("chute", "linestring"), ("pit", "polygon")][deep]
    spots = [[i % 90 * 1e-5 + r.choice([0, 2e-6]), i // 90 * 1e-5] for i in range(BLOCK + 9 + r.randrange(BLOCK))]
    # In every fourth table the first block is good.
    some = r.sample(range(BLOCK, len(spots)), r.choice([1, 2, 5])) if n % 4 == 3 else []
    some = some or r.sample(range(len(spots)), r.choice([0, 0, 0, 1, 2, 5]))
    bad = {i: r.choice(["longitude", "latitude"]) for i in some}
    for i, axis in bad.items():
        spots[i][axis == "latitude"] = r.choice([181.0, float("nan")])
    to, by = [1e-3, 1e-3], [1e-3, 0.0]
    cells: list[Any] = [[p] for p in spots]
    if kind == "chute":
        cells = [[[*p, r.randrange(9) * 1.0], [*to, r.randrange(99_000) * 1.0]] for p in spots]
    elif kind == "pit":
        cells = [[to, p, by, to] for p in spots]
    names, double = "xyz" if kind == "chute" else "xy", pa.float64()
    storage, meta = pa.binary(), {}
    if form == "wkb":
        head = [[1], [1002, 2], [3, 1, 4]][deep]
        cells = [struct.pack(f"<B{len(head)}I{len(sum(c, []))}d", 1, *head, *sum(c, [])) for c in cells]
    else:
        storage = pa.struct([(k, double) for k in names]) if form == "struct" else None
        storage = storage or pa.list_(pa.field(names, double), len(names))
        cells = [[dict(zip(names, p)) if form == "struct" else p for p in c] for c in cells]
        cells = [c[0] if kind == "post" else [c] if kind == "pit" else c for c in cells]
        for _ in range(deep):
            storage = pa.list_(storage)
        meta = {"ARROW:extension:name": f"geoarrow.{shape}"}
    array = pa.array(cells, storage)
    cuts = sorted(r.sample(range(len(cells)), 20))
    chunks = [array.slice(a, b - a) for a, b in zip([0, *cuts], [*cuts, len(cells)])]
    fields = [pa.field("id", pa.string()), pa.field("geometry", storage, metadata=meta)]
    ids = pa.array([f"R{i}" for i in range(len(cells))])
    return kind, pa.table([ids, pa.chunked_array(chunks)], schema=pa.schema(fields)), bad


def read(skip: list[str]) -> tuple[Any, dict[str, str]]:
    """The park without some files, and why this loxodrome cannot read others of its rules."""
    from loxodrome.rules import load

    errors = {Path(file): "" for file in skip}
    use = load.Use(PARK, errors=errors)
    errors |= {rule.file: rule.refused for rule in use.rules if rule.refused}
    return use, {str(file): why for file, why in errors.items() if str(file) not in skip}


def unread() -> None:
    print(json.dumps([version("loxodrome"), read([])[1]]))


def side(half: int, first: int, count: int, skip: list[str]) -> None:
    """Answer every second map and table with the loxodrome of this Python, one line for each answer."""
    from loxodrome.ext.tables import Table, open_map
    from loxodrome.rules import core
    from loxodrome.rules.errors import SchemaError
    from loxodrome.rules.run import Judge, Live, Map

    use, unable = read(skip)
    if unable:
        sys.exit(f"Cannot read {unable}")
    judges = {rule.rule.id: Judge(use.schema, rule) for rule in use.rules}

    def tell(name: str, said: object) -> None:
        print(name, json.dumps(said, default=str), sep="\t")

    def verdicts(out: Any) -> Rows:
        """All that an outcome holds, in an order that does not depend on how it was made."""
        said = dict(vars(out))
        # A finding of the schema names the place of its row, which an edit can change.
        said["findings"] = [{"key": f["key"]} if f["key"].startswith("schema.") else f for f in out.findings]

        def order(x: Any) -> tuple[str, str]:
            return x["key"] if isinstance(x, dict) else x, json.dumps(x, sort_keys=True)

        return {k: sorted(v, key=order) if isinstance(v, list) else v for k, v in said.items()}

    def judge(rows: Rows) -> Any:
        """The whole answers, the same in one outcome, and the ids of the rows that were refused."""
        with contextlib.closing(Map.of_rows(use.schema, rows)) as on:
            outs = [j.all(record_passes=True, record_skips=True) for j in judges.values()]
            whole: list[Any] = deepcopy([on.findings, *(vars(out) for out in outs)])
        for out in outs[1:]:
            outs[0].add(out)
        outs[0].findings.extend(whole[0])
        return whole, verdicts(outs[0]), {f["subjects"][0] for f in whole[0] if f["rule"] == "schema.geometry"}

    modules: list[tuple[str, bytes, str | None, str]] = []
    with tempfile.TemporaryDirectory() as tmp:
        for rule in use.rules:
            if rule.rule.id in KEPT:
                about, wasm = Path(tmp, "rule.json"), Path(tmp, "rule.wasm")
                about.write_text(rule.said(use.schema))
                args = ["--kinds", use.schema.module.__name__, str(rule.file), str(about), str(wasm), str(rule.times)]
                assert core.command("compile", args) == 0
                modules.append((rule.rule.id, wasm.read_bytes(), None, ""))
    for n in range(first + half, first + count, 2):
        r = random.Random(n)
        home = r.choice(HOMES)
        rows = random_map(r, home)
        whole, _, refused = judge(rows)
        tell(f"{n} whole", whole)
        run = core.Kept.capture(use.schema.layout, "", "", True, modules, json.dumps(rows), skips=True)
        tell(f"{n} kept", run.output(False))
        same, text, *_ = run.replay()
        if not same:
            tell(f"{n} kept check", text.split(". ")[0])
        with contextlib.closing(Map.of_rows(use.schema, rows)) as on:
            live = Live(on, use.rules, record_passes=True, record_skips=True)
            for i in range(5):
                change, rows = edit(r, home, rows, refused, i)
                live.change(change)
                said = verdicts(live.outcome())
                tell(f"{n} edit {i}", said)
                _, fresh, refused = judge(rows)
                if said != fresh:
                    tell(f"{n} edit {i} check", "the live answers are not those of a fresh judgement")
                on.use()
            for j in live.judges:
                j.close()
    for n in range(first + half, first + max(6, count // 4), 2):
        kind, table, bad = long_table(random.Random(n), n)
        given: Any = {kind: Table(table, crs="OGC:CRS84", z="mm" if kind == "chute" else None)}
        for recover in [False, True] if bad else [False]:
            try:
                with contextlib.closing(open_map(use.schema, recover=recover, **given)) as on:
                    judge_one = judges.get({"post": "post.pair", "chute": "chute.steep", "pit": "pit.sides"}[kind])
                    tell(f"{n} arrow {recover}", [on.findings, judge_one and vars(judge_one.all(record_passes=True))])
            except SchemaError as wrong:
                tell(f"{n} arrow {recover}", str(wrong))
                row, axis = (found := re.search(OUTSIDE, str(wrong))) and found.groups() or ("-1", "")
                if (bad.get(int(row)), int(row) // BLOCK) != (axis, min(bad, default=0) // BLOCK):
                    tell(f"{n} arrow {recover} check", f"{wrong}, where the bad rows are {sorted(bad.items())}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--maps", type=int, default=100)
    parser.add_argument("--first", type=int, default=0, help="the seed of the first map")
    args = parser.parse_args()
    if not Path(loxodrome.__file__ or "").is_relative_to(ROOT):
        sys.exit("This Python has another loxodrome than the checkout. Run make since-release.")
    here = f"{sys.version_info.major}.{sys.version_info.minor}"
    uv = ["uv", "run", "-q", "--isolated", "--no-project", "--python", here, "--refresh-package", "loxodrome"]
    with tempfile.TemporaryDirectory() as tmp:
        # Each loxodrome prints kinds.py in the folder that it reads, so the release gets a copy.
        shutil.copytree(ROOT / PARK, Path(tmp, PARK))
        shutil.copy(__file__, Path(tmp, "tests"))
        old_side = [*uv, "--with", "loxodrome[arrow]", "python", "-B", "-c"]
        start = "from tests.since_release import side, unread; "
        release, skip = json.loads(subprocess.check_output([*old_side, start + "unread()"], cwd=tmp))
        print(f"Release {release} from PyPI and this checkout")
        for file, why in skip.items():
            print(f"left out: {file}, which {release} cannot read: {why}")
        read(list(skip))  # So that the two below find the kinds.py of the checkout as it should be.
        runs = []
        for who, python, cwd in [("release", old_side, tmp), ("checkout", [sys.executable, "-B", "-c"], ROOT)]:
            for half in range(2):
                with Path(tmp, f"{who} {half}").open("w") as out:
                    command = [*python, f"{start}side({half}, {args.first}, {args.maps}, {list(skip)})"]
                    runs.append(subprocess.Popen(command, stdout=out, cwd=cwd))
        if any([run.wait() for run in runs]):
            return 2
        old, new = (
            dict(line.split("\t", 1) for part in Path(tmp).glob(f"{who} *") for line in part.read_text().splitlines())
            for who in ["release", "checkout"]
        )
    count: Counter[str] = Counter()
    shown: dict[str, list[str]] = {"differs": [], "failed": [], "failed, and in the release too": []}
    for name in old | new:
        kind = name.split()[1]
        a, b = old.get(name, ""), new.get(name, "")
        if name.endswith("check"):
            if b:
                shown["failed, and in the release too" if a == b else "failed"].append(f"{name}: {b}")
            continue
        count[f"{kind} compared"] += 1
        if a == b:
            continue
        for what, varies, why in EXPECTED.get(release, []):
            if what == kind and re.sub(varies, "", a) == re.sub(varies, "", b):
                count[f"{kind} differs as expected, {why}"] += 1
                break
        else:
            at = max(0, next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), 0) - 80)
            shown["differs"].append(f"{name}\n  release:  {a[at : at + 240]}\n  checkout: {b[at : at + 240]}")
    for what, texts in shown.items():
        count[what] = len(texts)
        print(*(f"{what}: {text}" for text in texts[:SHOWN]), sep="\n", end="\n" * bool(texts))
    print(*(f"{v} {k}" for k, v in sorted(count.items())), sep="\n")
    if bad := any(shown.values()):
        print("What `failed` and `differs` mean, and what to do, stands at the top of tests/since_release.py.")
    return int(bad)


if __name__ == "__main__":
    sys.exit(main())
