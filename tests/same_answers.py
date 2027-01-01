"""Compare whole reports of two checkouts byte for byte, for a change that must not move an answer.

Build each first, in a folder of its own:

    make page page/pieces.wasm host-bin measures

With `make park-layout park-sources park-rust test-geometry test-text test-frozen` BEFORE also gets the rules in Rust
and TypeScript. Then run

    python3 tests/same_answers.py BEFORE AFTER [--out FOLDER] [--quick]

Both judge the same maps with the same compiled modules, those of BEFORE. So its modules also open in AFTER.
BEFORE makes the maps, and the shapes near the poles come from tests/hunt/earth.py, which asks no engine.
Each report is one line, compared as it is. Nothing is rounded, sorted or left out. The last lines count the
reports, and beside them the modules that each checkout compiles itself. The exit code is 1 if any of them differs.
On four cores it takes about half an hour, most of it to replay and explain the kept runs.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import zlib
from collections import Counter
from collections.abc import Callable, Iterator
from copy import deepcopy
from itertools import zip_longest
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
CRS = "OGC:CRS84"
FOLDERS = [
    "example/playground",
    "example/nightly",
    "tests/park",
    "tests/survey",
    "tests/frozen",
    "tests/notices",
    "bench/along",
]
MAPS = ["example/data", "tests/park", "tests/survey/data", "tests/frozen/data", "tests/rewrite"]
# It counts for almost a second on each map, so it is a set of its own that judges only the stored ones.
SLOW = {"post_counts": "slow"}
TURN, POLE = 180_000_000_000, 90_000_000_000
# Zero, the date line from both sides, both poles, beside a pole, where a step east is a few micrometres, and between.
HOMES = {
    "zero": (0, 0),
    "date line": (-TURN, 0),
    "before the date line": (TURN - 7, 10_000_000_000),
    "north pole": (0, POLE),
    "south pole": (0, -POLE),
    "beside the north pole": (-TURN + 5, POLE - 40),
    "at 89 degrees": (12_000_000_000, 89_000_000_000),
    "past 89 degrees": (-TURN, 89_000_000_004),
    "at -89 degrees": (77_000_000_000, -89_000_000_000),
    "south": (135_000_000_000, -67_000_000_000),
    "north": (11_000_000_000, 48_000_000_000),
}
Rows = dict[str, Any]


# Maps


def drawn(origin: tuple[int, int], turn: int, x: int, y: int) -> list[int]:
    from tests.hunt import earth

    return list(earth.draw(origin, turn, x, y))


def moved(rows: Rows, home: tuple[int, int], turn: int) -> Rows | None:
    """The same drawing at another place. None if it is no small drawing around zero."""

    def shape(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: shape(v) if k == "shell" else v for k, v in value.items()}
        if value and isinstance(value[0], list):
            return [shape(v) for v in value]
        lon, lat, *rest = value
        if max(abs(lon), abs(lat)) > 1_000_000_000:
            raise ValueError
        return [*drawn(home, turn, round(lon * 111.319491), round(lat * 110.574276)), *rest]

    out = deepcopy(rows)
    try:
        for table in out.values():
            for row in table if isinstance(table, list) else []:
                for name, value in row.items():
                    numbers = isinstance(value, list) and value and isinstance(value[0], (list, int))
                    if name == "geometry" or numbers or isinstance(value, dict) and "shell" in value:
                        row[name] = shape(value)
    except (ValueError, TypeError):
        return None
    return out


def park(**tables: Any) -> Rows:
    rows: Rows = dict(crs=CRS, units={"pit": {"depth": "mm"}}, net=[], walk=[], kerb=[], post=[], slide=[], chute=[])
    return rows | {"pit": [], "corner": []} | tables


def thing(id: str, geometry: Any, **more: Any) -> Rows:
    return dict(id=id, geometry=geometry, **more)


def tolerances(quick: bool) -> Iterator[tuple[str, Rows]]:
    """Lines and shells whose gaps, overlaps and widths go through 1, 100, 200, 320 and 2000 µm."""
    # One step of the grid is 111 µm on the equator and 2 µm at 89 degrees, so the second goes through each limit finely.
    gaps = sorted({t + d for t in (0, 1, 100, 200, 320, 2000) for d in (-3, -2, -1, 0, 1, 2, 3)} | {50, 150, 260, 1000})
    for home in ["zero", "date line", "at 89 degrees", "beside the north pole", "south"]:
        at = HOMES[home]
        for gap in gaps[:: 4 if quick else 1]:
            for turn in (0, 90) if home != "beside the north pole" else (0, 37):

                def p(x: int, y: int, at: tuple[int, int] = at, turn: int = turn) -> list[int]:
                    return drawn(at, turn, x, y)

                post = [thing("P", p(0, 0), age_group=None), thing("Q", p(gap, 1_000_000), age_group=None)]
                post.append(thing("R", p(0, -1_000_000 - gap), age_group="all"))
                # Two sides of a frame are nearly as far from this one, and the farther side is drawn first.
                post.append(thing("S", p(6_000_000, 0), age_group=None))
                far, near = 1_500_000 + gap, -1_500_000
                fork = [p(9_000_000, far), p(3_000_000, far), p(3_000_000, near), p(9_000_000, near)]
                there = [p(0, 0), p(3_000_000, 0), p(1_000_000, gap)]
                beside = [p(1_000_000, gap), p(2_500_000, gap), p(2_500_000, 2_000_000)]
                sides = [p(0, 0), p(2_000_000, 0), p(2_000_000, gap), p(1_000_000, gap), p(1_000_000, 2_000_000)]
                yield (
                    f"tolerance {gap} um, {home}, turned {turn}",
                    park(
                        post=post,
                        slide=[
                            thing("A", there, posts=["P", "Q"], corner=None, age_group=None),
                            thing("B", beside, posts=["P", "R", "P"], corner=None, age_group=None),
                            thing("E", fork, posts=["S"], corner=None, age_group=None),
                        ],
                        chute=[
                            thing(
                                "C",
                                [[*q, z] for q, z in zip([*there, p(1_000_000, -500_000)], [2000, 900, 1500, None])],
                                into="T",
                                is_wet=True,
                                staffed=False,
                                has_rail=False,
                            ),
                            thing(
                                "D", [[*p(500_000, -gap), 1500], [*p(500_000, 900_000), 300]], into="T", is_wet=False
                            ),
                        ],
                        pit=[thing("T", dict(shell=sides + [p(gap, 2_000_000)]), depth=300)],
                        kerb=[
                            # Half of its length ends beside the drawn point in its middle.
                            thing("K", [[*p(0, 0), 100], [*p(1_000_000, 0), None], [*p(2_000_000 + gap, 0), 120]]),
                            thing("L", [[*p(0, 1_500_000), 100], [*p(2_000_000, gap - 200), 120]]),
                        ],
                        walk=[
                            thing("W", there, pace=1, beside=["V"], left="K", right="L", kerb=["K"]),
                            thing("V", beside, pace=2, beside=["W", "V"], left="L", right="K", kerb=["K", "L"]),
                        ],
                    ),
                )


def extents() -> Iterator[tuple[str, Rows]]:
    """Drawings that end just inside, on and outside 20 km, and surveys around 600 km."""
    for home, at in HOMES.items():
        for metres in (100, 19_990, 19_999, 20_000, 20_001, 20_015, 28_300, 45_000):
            for turn in (0, 45):
                far = drawn(at, turn, metres * 1_000_000, 0)
                side = drawn(at, turn, metres * 700_000, metres * 700_000)
                yield (
                    f"{metres} m, {home}, turned {turn}",
                    park(
                        # The long side runs up to eight metres below the post in its middle.
                        post=[
                            thing("P", list(at), age_group=None),
                            thing("Q", far, age_group=None),
                            thing("M", drawn(at, turn, metres * 500_000, 0), age_group=None),
                        ],
                        slide=[thing("A", [list(at), far, side], posts=["P", "Q"], corner=None, age_group=None)],
                        chute=[thing("C", [[*at, 0], [*far, 900]], into="T", is_wet=False)],
                        pit=[thing("T", dict(shell=[list(at), far, side]), depth=None)],
                    ),
                )


def windows() -> Iterator[tuple[str, Rows]]:
    """Surveys with an edge near a thing. Some are too large, too thin, cross themselves or run the other way round."""
    for home, at in HOMES.items():
        for size in (1_000_000, 100_000_000, 5_000_000_000, 100_000_000_000, 500_000_000_000, 599_000_000_000):
            for shift in (-2_000, -300, 0, 300, 2_000):

                def p(x: int, y: int, at: tuple[int, int] = at) -> list[int]:
                    return drawn(at, 30, x, y)

                shell = [p(-size, -size), p(shift, -size), p(shift, size), p(-size, size)]
                rows = park(
                    covers=dict(shell=shell, incoming_m={"frame.posts": 3}),
                    post=[thing("P", list(at), age_group=None), thing("Q", p(-900_000, 0), age_group=None)],
                    slide=[thing("A", [p(-700_000, 0), p(0, 0)], posts=["P"], corner=None, age_group=None)],
                )
                yield f"survey {size} um and {shift} um, {home}", rows
        for name, corners in {
            "thin": [(0, 0), (1_000_000, 0), (1_000_000, 100)],
            "crossed": [(0, 0), (1_000_000, 1_000_000), (1_000_000, 0), (0, 1_000_000)],
            "clockwise": [(-900_000, -900_000), (-900_000, 900_000), (900_000, 900_000), (900_000, -900_000)],
            "two corners": [(0, 0), (1_000_000, 0), (0, 0)],
        }.items():
            shell = [drawn(at, 0, x, y) for x, y in corners]
            rows = park(post=[thing("P", list(at), age_group=None)], covers=dict(shell=shell))
            yield f"{name} survey, {home}", rows
            rows = park(pit=[thing("T", dict(shell=shell), depth=10)], post=[thing("P", list(at), age_group=None)])
            yield f"{name} pit, {home}", rows
    for lon, lat in [(0, 0), (175_000_000_000, 0), (0, 84_000_000_000), (0, 87_000_000_000)]:
        for step in (5_380_000_000, 5_389_000_000, 5_390_000_000, 5_396_000_000, 5_430_000_000, 9_000_000_000):
            shell = [[lon, lat], [lon, lat + min(step, POLE - lat)], [(lon + step + TURN) % (2 * TURN) - TURN, lat]]
            rows = park(covers=dict(shell=shell), post=[thing("P", [lon, lat], age_group=None)])
            yield f"survey of {step} ndeg from {lon} {lat}", rows


def damaged(base: Rows) -> Iterator[tuple[str, Rows]]:
    """Rows and headers to refuse, each with the good ones beside it."""
    base = json.loads(json.dumps(base))
    table = next(k for k, v in base.items() if isinstance(v, list) and v and "geometry" in v[0])

    def corner(rows: Rows, change: Callable[[list[Any]], object]) -> None:
        shape = rows[table][0]["geometry"]
        shape = shape["shell"] if isinstance(shape, dict) else shape
        change(shape[0] if isinstance(shape[0], list) else shape)

    def put(axis: int, value: Any) -> Callable[[Rows], None]:
        return lambda rows: corner(rows, lambda c: c.__setitem__(axis, value))

    changes: dict[str, Callable[[Rows], object]] = {
        f"axis {axis} is {value!r}": put(axis, value)
        for axis, value in [
            (0, TURN - 1), (0, TURN), (0, TURN + 1), (0, -TURN), (0, -TURN - 1), (0, 2 * TURN), (0, 1.5), (0, 2.0), (0, None),
            (1, POLE), (1, POLE + 1), (1, -POLE), (1, -POLE - 1), (1, 1e30), (1, "0"), (1, True), (1, 2**63), (1, -(2**63) - 1),
        ]
    }  # fmt: skip
    changes |= {
        "one number": lambda rows: corner(rows, lambda c: c.pop()),
        "five numbers": lambda rows: corner(rows, lambda c: c.extend([1, 2, 3])),
        "no geometry": lambda rows: rows[table][0].pop("geometry"),
        "null geometry": lambda rows: rows[table][0].update(geometry=None),
        "empty geometry": lambda rows: rows[table][0].update(geometry=[]),
        "one point twice": lambda rows: rows[table][0].update(geometry=[[5, 5], [5, 5]]),
        "a shell without area": lambda rows: rows[table][0].update(geometry=dict(shell=[[0, 0], [9, 0], [18, 0]])),
        "an unknown field": lambda rows: rows[table][0].update(mower=1),
        "the same id twice": lambda rows: rows[table].append(rows[table][0]),
        "no id": lambda rows: rows[table][0].pop("id"),
        "no crs": lambda rows: rows.pop("crs"),
        "another crs": lambda rows: rows.update(crs="EPSG:3857"),
        "an unknown table": lambda rows: rows.update(shed=[]),
        "a table that is a number": lambda rows: rows.update({table: 3}),
        "the survey is a number": lambda rows: rows.update(covers=3),
    }
    for name, change in changes.items():
        rows = deepcopy(base)
        change(rows)
        yield name, rows


def edits(rows: Rows, index: int) -> list[Rows]:
    """Move a drawing by a step, damage it, repair it, remove another and draw a survey around zero."""
    crs, units = rows.get("crs"), {k: rows[k] for k in ("units",) if k in rows}
    found = [(k, row) for k, v in rows.items() if isinstance(v, list) for row in v if isinstance(row, dict)]
    found = [(k, row) for k, row in found if "id" in row and isinstance(row.get("geometry"), (list, dict))]
    if not found:
        return []
    table, row = found[index % len(found)]

    def with_corner(change: Callable[[list[Any]], object]) -> Rows:
        copy = deepcopy(row)
        shape = copy["geometry"]["shell"] if isinstance(copy["geometry"], dict) else copy["geometry"]
        change(shape[-1] if shape and isinstance(shape[-1], list) else shape)
        return dict(crs=crs, **units, **{table: [copy]})

    def step(c: list[Any]) -> None:
        c[1] += 1 if c[1] < POLE else -1

    def outside(c: list[Any]) -> None:
        c[0] = TURN + 1

    try:
        out = [with_corner(step), with_corner(outside)]
    except (TypeError, IndexError):
        return []
    out.append(dict(crs=crs, **units, **{table: [row]}))
    out.append(dict(crs=crs, removed=[found[(index + 1) % len(found)][1]["id"]]))
    shell = [[-90_000, -90_000], [90_000, -90_000], [90_000, 90_000], [-90_000, 90_000]]
    return [*out, dict(crs=crs, covers=dict(shell=shell)), dict(crs=crs, covers=None)]


def coordinates(rows: Rows) -> list[list[int]]:
    """Cuts through the drawings, so that several pieces get work."""
    found: list[list[int]] = []

    def walk(value: Any) -> None:
        if isinstance(value, list) and len(value) in (2, 3) and all(type(v) is int for v in value[:2]):
            found.append(value)
        elif isinstance(value, (list, dict)):
            for one in value.values() if isinstance(value, dict) else value:
                walk(one)

    for table in rows.values():
        for row in table if isinstance(table, list) else []:
            walk(row.get("geometry") if isinstance(row, dict) else None)
    return [sorted({c[axis] for c in found if abs(c[axis]) < TURN >> axis})[1:4] for axis in (0, 1)]


class Maps:
    """The maps of one rule folder by name, each with its edits."""

    def __init__(self) -> None:
        self.all: dict[str, tuple[str, list[Rows], bool]] = {}

    def add(self, name: str, rows: Rows | str, edited: bool = False, deep: bool = False) -> None:
        """A deep one is also judged by the command, kept, replayed and explained."""
        text = rows if isinstance(rows, str) else json.dumps(rows)
        self.all[name] = text, edits(json.loads(text), len(self.all)) if edited else [], deep


def cases(out: Path, quick: bool) -> None:
    """Compile the rules and write the maps. Only the first checkout does this, for both."""
    from loxodrome.rules.load import Use

    stored = {str(f): f.read_text() for d in MAPS for f in sorted(Path(d).glob("*.json"))}
    with (out / "cases.jsonl").open("w") as file:
        for folder in FOLDERS:
            use = Use(Path(folder))
            made = out / "modules" / folder
            made.mkdir(parents=True, exist_ok=True)
            sets: dict[str, list[str]] = {"py": compiled(use, made)}
            for ending in ("rs", "ts"):
                names = sorted(p.stem for p in Path(folder, "rules").glob(f"*.{ending}"))
                target = {"tests/frozen": "target/frozen", "example/playground": "page"}.get(folder, "target")
                for name in names:
                    if (path := Path(target, f"{name}.{ending}.wasm")).is_file():
                        sets.setdefault(SLOW.get(name, ending), []).append(str(path.resolve()))
            info = dict(
                folder=folder,
                layout=use.schema.layout,
                sets=sets,
                measures=[str(p.resolve()) for p in sorted(Path(folder, "measures").glob("*.wasm"))],
            )
            print(f"{folder}: " + ", ".join(f"{len(v)} {k} modules" for k, v in sets.items()), flush=True)
            maps = Maps()
            for name, text in stored.items():
                maps.add(name, text, True, True)
            around(maps, use, info, made, quick)
            if folder == "tests/park":
                shapes(maps, quick)
            file.write(json.dumps(info) + "\n")
            for name, (text, changes, deep) in maps.all.items():
                # A sweep judges with the Python modules. Those in Rust and TypeScript ask the same words.
                wide = deep or name.startswith("park ")
                case = dict(folder=folder, name=name, data=text, edits=changes, deep=deep, wide=wide)
                file.write(json.dumps(case) + "\n")


def around(maps: Maps, use: Any, info: Rows, made: Path, quick: bool) -> None:
    """What the fuzzer draws for each rule near zero, the same at the other homes, and damaged rows."""
    from loxodrome.rules import core

    base = None
    for rule in use.rules:
        module = (made / f"{rule.file.stem}.wasm").read_bytes()
        fuzzer = core.Fuzzer(use.schema.layout, [module], own(info), {rule.rule.id: rule.times})
        for i in range(2 if quick or len(use.rules) > 20 else 6):
            rows = json.loads(fuzzer.map(11, i, False))
            if base is None and any("geometry" in row for t in rows.values() if isinstance(t, list) for row in t[:1]):
                base = rows
            name = f"fuzz {rule.rule.id} {i}"
            maps.add(name, rows, i == 0)
            for n, (home, at) in enumerate(HOMES.items()):
                # Each map at several homes, and each home with several maps.
                if (n + i) % 3 == 0 and (there := moved(rows, at, 17 * n)):
                    maps.add(f"{name}, {home}", there, n % 6 == 0)
        maps.add(f"fuzz {rule.rule.id} faulty", fuzzer.map(11, 1, True))
    for name, rows in damaged(base) if base else ():
        maps.add(name, rows)


def shapes(maps: Maps, quick: bool) -> None:
    """The park has the most rules, so it gets the sweeps."""
    from tests.hunt.maps import altered, limits, park_map

    for i in range(5 if quick else 45):
        maps.add(f"park {i}", park_map(i), i % 5 == 0, i < 5)
        if i % 9 == 0:
            maps.add(f"park {i} altered", altered(park_map(i)))
    maps.add("limits", limits(), True, True)
    for name, rows in [*tolerances(quick), *extents(), *windows()]:
        maps.add(name, rows, "0 um, " in name)
    for name, rows in damaged(park_map(5)):
        maps.add(f"{name}, park", rows)


def own(info: Rows) -> list[bytes]:
    return [Path(p).read_bytes() for p in info["measures"]]


def compiled(use: Any, out: Path) -> list[str]:
    from loxodrome.rules import core

    paths = []
    for rule in use.rules:
        said, module = out / f"{rule.file.stem}.json", out / f"{rule.file.stem}.wasm"
        said.write_text(rule.said(use.schema))
        kinds = ["--kinds", use.schema.module.__name__, str(rule.file)]
        if core.command("compile", [*kinds, str(said), str(module), str(rule.times)]):
            raise SystemExit(f"could not compile {rule.file}")
        paths.append(str(module.resolve()))
    return paths


# Reports


class Reports:
    """One line for each report: its name as JSON, a tab, and the report without a change."""

    def __init__(self, path: Path) -> None:
        self.file = path.open("w")

    def tell(self, name: list[str], run: Callable[..., str], *args: Any) -> str | None:
        """Name the host, what it did, the rules and the map."""
        text = None
        try:
            text = said = run(*args)
        except Exception as wrong:  # A refusal is an answer too. Compare its words.
            said = json.dumps([type(wrong).__name__, str(wrong)])
        self.file.write(f"{json.dumps(name)}\t{said}\n")
        return text


def read(out: Path) -> Iterator[tuple[Rows, Rows]]:
    info: Rows = {}
    with (out / "cases.jsonl").open() as file:
        for line in file:
            row = json.loads(line)
            if "layout" in row:
                info = row
            else:
                yield info, row


def sets(info: Rows, case: Rows) -> Iterator[tuple[str, list[str], list[Rows]]]:
    """The modules to judge a map with, and its edits."""
    for ending, paths in info["sets"].items():
        if ending == "py" or case["wide"] and ending != "slow":
            yield ending, paths, case["edits"]
        elif case["deep"] and case["name"].endswith(".json"):
            yield ending, paths, []


def modules(info: Rows, ending: str) -> list[tuple[str, bytes, str | None, str]]:
    return [(Path(p).name, Path(p).read_bytes(), None, "") for p in [*info["sets"][ending], *info["measures"]]]


def python(side: str, out: Path) -> None:
    """The rule bodies in Python, on the engine of the extension."""
    from loxodrome.rules.load import Use
    from loxodrome.rules.run import Judge, Map

    def answers(on: Map, judges: list[Judge], edit: Rows | None) -> str:
        changed = None if edit is None else on.change(edit)
        on.use()
        said = [repr(vars(j.all(record_passes=True, record_skips=True))) for j in judges]
        return json.dumps([repr(changed), repr(on.findings), *said])

    def first(opened: list[Map], schema: Any, judges: list[Judge], data: str) -> str:
        opened.append(Map.of_rows(schema, data))
        return answers(opened[0], judges, None)

    to = Reports(out / f"{side}.python")
    use, judges = None, []
    for info, case in read(out):
        if use is None or str(use.folder) != info["folder"]:
            use = Use(Path(info["folder"]))
            judges = [Judge(use.schema, rule) for rule in use.rules if not rule.refused]
        name, opened = [info["folder"], case["name"]], []
        to.tell(["python", "whole", *name], first, opened, use.schema, judges, case["data"])
        for on in opened:
            for i, edit in enumerate(case["edits"]):
                to.tell(["python", f"edit {i}", *name], answers, on, judges, edit)
            on.close()


def native(side: str, out: Path) -> None:
    """Compiled modules in the host: whole reports in one piece and in several."""
    from loxodrome.rules import core

    def opened(info: Rows, ending: str) -> Any:
        settings = json.dumps([{}, {}, True, True])
        try:
            return core.Pieces(info["layout"], [m[1] for m in modules(info, ending)], "", settings)
        except ValueError as wrong:  # The rules of a benchmark have no examples.
            return wrong

    def joined(worker: Any, data: str, cuts: list[list[int]]) -> str:
        if isinstance(worker, ValueError):
            raise worker
        work = json.loads(worker.cut(data, cuts, 4096, "{}"))
        pieces = zip(work["plan"]["pieces"], work["rows"], strict=True)
        replies = [json.loads(worker.work(json.dumps(p), rows)) for p, rows in pieces]
        report: str = worker.join(json.dumps(work["plan"]), json.dumps(replies[::-1]))
        return json.dumps(work) + report

    to = Reports(out / f"{side}.native")
    workers: dict[str, Any] = {}
    for info, case in read(out):
        data = case["data"]
        for ending, _, _ in sets(info, case):
            name = [f"{info['folder']} {ending}", case["name"]]
            if name[0] not in workers:
                workers[name[0]] = opened(info, ending)
            to.tell(["native", "one piece", *name], joined, workers[name[0]], data, [[], []])
            to.tell(["native", "pieces", *name], joined, workers[name[0]], data, cuts_of(data))


def keep(side: str, out: Path) -> None:
    """Keep a run of each stored map with each set of rules, and ask the command for the same report."""
    from loxodrome.rules import core

    def kept(info: Rows, ending: str, data: str, file: Path) -> str:
        run = core.Kept.capture(info["layout"], "", "", True, modules(info, ending), data, skips=True)
        line, body = run.pack()
        file.write_bytes(line.encode() + b"\n" + zlib.compress(body, 1))
        return json.dumps([line, *run.output(False), *run.output(True)])

    to = Reports(out / f"{side}.keep")
    layout, rows = out / side / "layout.json", out / side / "map.json"
    for info, case in read(out):
        for ending, paths, _ in sets(info, case) if case["deep"] else ():
            # Opening forty modules takes a second, so keep a map of another folder with one language only.
            if ending != "py" and case["name"].endswith(".json") and not case["name"].startswith(info["folder"]):
                continue
            name = [f"{info['folder']} {ending}", case["name"]]
            file = out / "kept" / side / f"{re.sub('[^a-z0-9]+', '-', ' '.join(name).lower())}.lox"
            to.tell(["native", "kept", *name], kept, info, ending, case["data"], file)
            layout.write_text(info["layout"])
            rows.write_text(case["data"])
            argv = ["--record-passes", "--record-skips", str(layout), str(rows), *paths, *info["measures"]]
            to.tell(["native", "lox-judge", *name], ran, ["target/debug/lox-judge", *argv], str(out / side))


def ran(argv: list[str], without: str = "") -> str:
    got = subprocess.run(argv, capture_output=True, text=True, timeout=300)
    return json.dumps([got.returncode, got.stdout, got.stderr]).replace(without or "\0", "")


def cuts_of(data: str) -> list[list[int]]:
    try:
        return coordinates(json.loads(data))
    except (ValueError, TypeError, AttributeError):
        return [[0], [0]]


def fuzz(side: str, out: Path) -> None:
    """What `lox fuzz` asks, with fixed seeds: the map it makes and every check on it."""
    from loxodrome.rules import core
    from loxodrome.rules.load import Use

    to = Reports(out / f"{side}.fuzz")
    for folder, info in {info["folder"]: info for info, _ in read(out)}.items():
        for rule in Use(Path(folder)).rules:
            module = (out / "modules" / folder / f"{rule.file.stem}.wasm").read_bytes()
            fuzzer = core.Fuzzer(info["layout"], [module, module], own(info), {rule.rule.id: rule.times})
            for seed, i in [(seed, i) for seed in range(3) for i in range(8)]:
                name = [f"{folder} {rule.rule.id}", f"seed {seed}, map {i}"]
                data = to.tell(["native", "fuzz map", *name], fuzzer.map, seed, i, i == 5)
                if data is None:
                    continue
                asked = [(mode, "") for mode in ("whole", "against", "repeat", "pieces")]
                asked += [("edit", json.dumps(e)) for e in edits(json.loads(data), i)[:3]]
                for n, (mode, edit) in enumerate(asked):
                    cuts = cuts_of(data) if mode == "pieces" else [[], []]
                    to.tell(["native", f"fuzz {mode} {n}", *name], fuzzer.run, data, mode, edit, cuts)


def replays(side: str, out: Path) -> None:
    """Runs kept by both checkouts and by old releases: judged again, and explained."""
    from loxodrome.rules.keep import open_run

    def replay(run: Any) -> str:
        return json.dumps([run.replay(), run.output(False), run.output(True)])

    to = Reports(out / f"{side}.replays")
    for path in [*sorted((out / "kept").glob("*/*.lox")), *sorted(Path("tests").glob("*.lox"))]:
        name = f"{path.parent.name}/{path.name}"
        run = open_run(path)
        again = to.tell(["native", "replay", "kept", name], replay, run)
        if again is None or not json.loads(again)[0][0]:
            print(f"{side}: {name} does not replay to the same answers", flush=True)
        said = json.loads(run.output(False)[1])
        keys: dict[tuple[str, str], None] = {}
        for part in (said, said.get("tried") or {}):
            keys |= {(row["rule"], row["key"]): None for row in part.get("findings", []) + part.get("gaps", [])}
            keys |= {(key.split("/")[0], key): None for key in part.get("passed") or []}
        by_rule: Counter[str] = Counter()
        for rule, key in keys:
            by_rule[rule] += 1
            if by_rule[rule] <= 3:
                to.tell(["native", f"explain {key}", rule, name], run.explain, rule, key, None)


def commands(side: str, out: Path) -> None:
    """The commands as a person runs them, with their exit codes."""
    to = Reports(out / f"{side}.commands")
    asked = []
    for folder in FOLDERS:
        asked.append(["check", "--text", folder])
        maps = sorted(Path(folder).glob("*.json")) + sorted(Path(folder, "data").glob("*.json"))
        for path in maps + ([Path("example/data/playground.json")] if folder == "example/playground" else []):
            asked.append(["judge", "--text", folder, str(path)])
            asked.append(["--json", "judge", folder, str(path)])
    for rule in ["slide_gap", "chute_enters", "walk_outline"]:
        asked.append(["--json", "fuzz", f"tests/park/rules/{rule}.py", "--seed", "3", "--cases", "40"])
    for argv in asked:
        what = argv[1] if argv[0] == "--json" else argv[0]
        to.tell(["command", what, " ".join(argv), ""], ran, [".venv/bin/lox", *argv])


def built(side: str, out: Path) -> None:
    """The modules that each checkout compiles from its own rules.

    A rule names the digest of the measurements it calls, and those contain the path of their checkout. Only that is
    left out here.
    """
    from loxodrome.rules import core
    from loxodrome.rules.load import Use

    def module(path: str, digests: list[str]) -> str:
        text = Path(path).read_bytes().hex()
        for digest in digests:
            text = text.replace(digest.encode().hex(), "")
        return text

    to = Reports(out / f"{side}.built")
    for folder in FOLDERS:
        made = out / side / folder
        made.mkdir(parents=True, exist_ok=True)
        for path in compiled(Use(Path(folder)), made):
            digests = [core.digest(p.read_bytes()) for p in Path(folder, "measures").glob("*.wasm")]
            to.tell(["module", "module", folder, Path(path).stem], module, path, digests)


def page(side: str, out: Path) -> None:
    script = HERE.with_suffix(".mjs")
    with (out / f"{side}.page").open("w") as file:
        node = subprocess.Popen(["node", str(script)], stdin=subprocess.PIPE, stdout=file, text=True)
        assert node.stdin
        for info, case in read(out):
            for ending, paths, changes in sets(info, case):
                line = dict(name=case["name"], set=f"{info['folder']} {ending}", layout=info["layout"], modules=paths)
                line |= dict(measures=info["measures"], data=case["data"], cuts=cuts_of(case["data"]))
                node.stdin.write(json.dumps(line | dict(edits=[json.dumps(e) for e in changes])) + "\n")
        node.stdin.close()
        if node.wait():
            raise SystemExit("the page stopped")


# Comparison

PARTS = dict(
    python=python, native=native, page=page, fuzz=fuzz, keep=keep, built=built, commands=commands, replays=replays
)
# Two parts of both checkouts at once. The kept runs of both must be there before either replays them.
TOGETHER = [["python", "native"], ["page", "fuzz"], ["keep", "built"], ["commands", "replays"]]


def compare(out: Path, part: str, counts: Counter[str], homes: Counter[str]) -> int:
    differ = 0
    with (out / f"before.{part}").open() as one, (out / f"after.{part}").open() as other:
        for a, b in zip_longest(one, other):
            name = (a or b).partition("\t")[0]
            host, what, _, case = json.loads(name)
            counts[f"{host}, {re.sub(r'^(explain|edit|fuzz [a-z]+) .*', r'\1', what)}"] += 1
            homes.update(home for home in HOMES if case.endswith(f", {home}") or f", {home}, turned" in case)
            if a != b:
                differ += 1
                if differ <= 3:
                    print(f"DIFFERS {name}\n  before {(a or '')[:3000]}\n  after  {(b or '')[:3000]}")
    return differ


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--out", type=Path, default=Path("target/same-answers"))
    parser.add_argument("--quick", action="store_true", help="fewer maps")
    parser.add_argument("--part", help=argparse.SUPPRESS)
    args = parser.parse_args()
    out = args.out.resolve()
    if args.part:
        sys.path.insert(0, os.getcwd())
        if args.part == "cases":
            cases(out, args.quick)
        else:
            PARTS[args.part](args.before.name, out)
        return 0
    sides = dict(before=args.before.resolve(), after=args.after.resolve())
    for side in sides:
        (out / "kept" / side).mkdir(parents=True, exist_ok=True)
        (out / side).mkdir(exist_ok=True)

    def start(side: str, part: str) -> subprocess.Popen[bytes]:
        argv = [".venv/bin/python", str(HERE), side, side, "--out", str(out), "--part", part]
        env = os.environ | {"PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.Popen([*argv, *(["--quick"] if args.quick else [])], cwd=sides[side], env=env)

    if start("before", "cases").wait():
        return 2
    counts: Counter[str] = Counter()
    homes: Counter[str] = Counter()
    differ = 0
    for parts in TOGETHER:
        started = {(side, part): start(side, part) for part in parts for side in sides}
        if stopped := [name for name, one in started.items() if one.wait()]:
            print(f"Stopped: {stopped}")
            return 2
        for part in parts:
            differ += compare(out, part, counts, homes)
            print(f"{part}: {sum(counts.values())} compared so far, {differ} differ", flush=True)
    for name, count in sorted(counts.items()):
        print(f"{count:7} {name}")
    print("At " + ", ".join(f"{name}: {count}" for name, count in homes.items()))
    built = counts.pop("module, module", 0)
    print(f"{sum(counts.values())} reports and {built} modules compared, {differ} differ")
    return 1 if differ else 0


if __name__ == "__main__":
    raise SystemExit(main())
