"""Compare live Rust watch answers with independently built ordinary park modules.

Run .venv/bin/python bench/rust_edits.py after make measures. One JSON line
per matching body, map and settings edit. Resume with --rules NAME --start N
--count M. A run begins by judging the state immediately before N.
"""

from __future__ import annotations

import argparse
import json
import os
import random
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic_ns
from typing import TYPE_CHECKING, Any

from loxodrome.rules import core
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import printed
from loxodrome.rules.watch import _diff, _Watch
from loxodrome.rules.watch_build import Compiler, Module

if TYPE_CHECKING or __package__:
    from .instant import PARK, checkout
else:
    from instant import PARK, checkout

RULES = ("post_clear", "post_room", "post_load", "post_near")
ROWS = Path("map.json")
Record = dict[str, Any]


class _Final(Compiler):
    """Keep Cargo and finished modules, but start each judgement from scratch."""

    def build(self, rebuild: bool, base: bytes, retire: Callable[[], None] | None = None) -> Module:
        builds = Builds(self.work)
        builds.stage(PARK)
        folder = builds.root / PARK
        layout = printed("layout", folder / "schema.toml")
        measures = tuple(p.read_bytes() for p in sorted((folder / "measures").glob("*.wasm")))
        times = core.budgets(str(folder / "budgets.toml")).get(self.file.stem.replace("_", "."), (1, ""))[0]
        # Run make foreign-plain, including the native declaration, ordinary
        # rule profile and schema stamp check, in a separate target.
        wasm = builds.plain(self.file, times)
        source = core.digest((builds.root / self.file).read_bytes())
        return Module(layout, measures, wasm, source, times, core.rule_section(wasm))


def _body(name: str, source: str, n: int, i: int) -> str:
    # Change both the operation and its operand. Preserve most examples.
    if name == "post_clear" and i % 3 != 2:
        old, new = "mm(300.0)", f"mm({299.55 + n * 0.001:.3f})"
    elif name == "post_room" and i % 3 == 0:
        old, new = "near::<Frame>(post, meters(2.1))", f"near::<Frame>(post, mm({1510 + n * 0.6:.1f}))"
    elif name in ("post_clear", "post_room"):
        old = "post.distance_to(frame)?"
        new = f"{old}.max(mm({n + 10}.0))" if i % 3 == 1 else f"{old}.min(mm({1510 + n * 0.5:.1f}))"
    elif name == "post_near":
        old = "post.place().distance_to(frame)?"
        new = f"{old}.min(mm({1010 + n * 2}.0))" if i % 2 else f"{old}.max(mm({n * 0.3:.1f}))"
    else:
        old = "measured(count)"
        value = f"count * {n + 2}" if i % 2 else f"count + {n + 1}"
        if i % 31 == 3:
            value = f"count * {2**63 - 1 - n}"  # Overflow on the map.
        if i % 31 == 5:
            value = f"[count][count as usize + {n}]"  # A bounds trap.
        new = f"measured(if count > 2 {{ {value} }} else {{ count }})"
    assert source.count(old) == 1
    source = source.replace(old, new)
    if i % 13 == 6:
        start = f'Rule::new("{name.replace("_", ".")}", '
        source = source.replace(start, start + "1")
    if i % 29 == 8:
        # Set the rule aside and recover on the next save.
        source = source.replace(".fails(", '.no_verdict("absent", "missing_link").fails(', 1)
    return source


def _map(rng: random.Random, name: str) -> str:
    posts: list[Record] = [
        dict(id=f"P/{i}", geometry=[i * 50000, 0], age_group=None) for i in range(rng.randint(5, 21))
    ]
    posts[1]["geometry"] = [2696, 0]
    slides = []
    for i, post in enumerate(posts):
        x = post["geometry"][0]
        y = rng.randint(500, 24000)
        owner = "P/0" if i < 3 else rng.choice(posts[1:])["id"]
        slide: Record = dict(id=f"S@{i}", geometry=[[x - 5000, y], [x + 5000, y]], age_group="toddlers", posts=[owner])
        if i >= 3:
            slide["age_group"] = rng.choice(["toddlers", None, "all"])
            if rng.randrange(4) == 0:
                slide.pop("age_group")
            if name != "post_load" and rng.randrange(7) == 0:
                slide.pop("posts")
            elif rng.randrange(3) == 0:
                slide["posts"] = [owner] * rng.randint(2, 5)
        slides.append(slide)
    rows = dict(crs="OGC:CRS84", post=posts, slide=slides, net=[])
    if name != "post_load" and rng.randrange(12) == 0:
        rows.pop(rng.choice(["slide", "post", "net"]))
    return json.dumps(rows)


def _override(settings: str, rng: random.Random, i: int) -> str:
    # Alternate odd and even values so the limit changes on every edit.
    limit = rng.randrange(450, 950) * 2 + i % 2
    count = rng.randrange(1, 5) * 2 + i % 2
    settings = settings.replace('"passage_mm"', f'{limit}\nwhy = "Keep a path open"')
    settings = settings.replace("max_gap_mm = 500", f"max_gap_mm = {limit}")
    settings = settings.replace("crowded_at = 2", f"crowded_at = {count}")
    return ("trial = true\n" if i % 2 else "") + settings


def _answer(watch: _Watch, last: Record) -> Record:
    current = watch.inputs()
    if watch.compiler.live:
        # Even on traps and bad examples compare the actual preview,
        # before watch can replace it with a normal build.
        if current["sources"] != watch.sources:
            watch.compile(current)
        result = watch._judge(current)
    else:
        result = watch.evaluate(current)
    assert watch.module and not result["judge"]["problems"], result
    assert result["build"].pop("preview", False) is watch.compiler.live
    builds = result["judge"]["builds"]
    build = builds[watch.name] = builds[watch.name].copy()
    assert build["source"] == watch.module.source == core.digest(watch.file.read_bytes())
    assert build.pop("module") == core.digest(watch.module.wasm)
    return dict(result, diff=_diff(last, result))


def _compare(live: _Watch, compiler: _Final, last: Record, counts: Counter[str], turn: str) -> Record:
    fresh = _Watch(compiler.work / "serial", live.file, ROWS, None)
    fresh.fresh, fresh.compiler = True, compiler
    try:
        start = monotonic_ns()
        actual = _answer(live, last)
        ready = monotonic_ns()
        expected = _answer(fresh, last)
        if not counts:
            counts["watch_ms"] = round((ready - start) / 1e6)
            counts["then_final_ms"] = round((monotonic_ns() - ready) / 1e6)
        assert live.module and fresh.module
        a, b = json.loads(live.module.section), json.loads(fresh.module.section)
        if a.pop("reads") != b.pop("reads"):
            counts["different_imports"] += 1
        assert a == b, f"{turn}: declarations differ"
        x, y = json.dumps(actual), json.dumps(expected)
        if x != y:
            at = len(os.path.commonprefix([x, y]))
            raise AssertionError(f"{turn} at {at}\nwatch {x[at : at + 300]}\nfinal {y[at : at + 300]}")
        counts["matched"] += 1
        counts["changes"] += len(actual["diff"])
        counts["failed_examples"] += int(any(actual["examples"].values()))
        for report in (actual["judge"], actual["judge"]["tried"]):
            for key in ("findings", "gaps", "stopped"):
                counts[key] += len(report[key])
        return expected
    finally:
        if fresh.opened is not None:
            core.drop_map(fresh.opened)
        if live.opened is not None:
            core.select(live.opened)


def _run(watch: _Watch, compiler: _Final, seed: int, start: int, count: int) -> None:
    file, name = watch.file, watch.file.stem
    original, settings = file.read_text(), watch.settings.read_text()
    watch.override.parent.mkdir(parents=True, exist_ok=True)
    numbers = random.Random(f"{seed}/{name}").sample(range(900), 900)
    last: Record = {}
    try:
        for i in range(start - 1, start + count):
            rng = random.Random(f"{seed}/{name}/{i}")
            source = original if i < 0 else _body(name, original, numbers[i], i)
            rows, override = _map(rng, name), _override(settings, rng, i)
            counts: Counter[str] = Counter()
            for path, data in ((file, source), (ROWS, rows), (watch.override, override)):
                pending = Path("saving")
                pending.write_text(data)
                pending.replace(path)
                if i < start and path != watch.override:
                    continue
                last = _compare(watch, compiler, last, counts, f"{name} {seed=} {i=} {path}")
            if i >= start:
                assert watch.module
                print(json.dumps(dict(rule=name, seed=seed, index=i, source=watch.module.source, **counts)), flush=True)
    finally:
        watch.compiler.close()
        if watch.opened is not None:
            core.drop_map(watch.opened)
        file.write_text(original)


def main() -> None:
    """Give each rule and edit its own reproducible draw, independent of the selected range."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rules", choices=RULES, nargs="+", default=RULES)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=250)
    args = parser.parse_args()
    if args.start < 0 or args.count < 1 or args.start + args.count > 900:
        parser.error("choose a nonempty range of body indices from 0 through 899")
    assert (PARK / "measures/park-measures.wasm").is_file(), "run make measures"
    origin, selected = Path.cwd(), core.selected()
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        checkout(root, False)
        os.chdir(root)
        try:
            (root / "live").mkdir()
            (root / "plain").mkdir()
            cargo = None
            for name in args.rules:
                file = PARK / f"rules/{name}.rs"
                watch = _Watch(root / "live", file, ROWS, None)
                watch.compiler.live = True
                watch.cargo = cargo
                _run(watch, _Final(root / "plain", file), args.seed, args.start, args.count)
                cargo = watch.cargo
        finally:
            os.chdir(origin)
            core.select(selected)


if __name__ == "__main__":
    main()
