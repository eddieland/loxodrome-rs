"""Measure twenty edits to park rules and three controls in each language.

From a checkout with the build tools installed run
`uv run --locked python -m bench.decisions`. Under target/decision-trials,
give a reader just one numbered page.html or the corresponding pair of JSON
reports. Keep the key in scores.json and the evidence directory separate.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any

Record = dict[str, Any]
PARK = Path("tests/park")
RULES = PARK / "rules"


@dataclass(frozen=True)
class Run:
    """Inputs and a hand-derived expected status, independent of the observer."""

    source: str
    rows: Record
    status: str
    limit: int | None = None

    @property
    def key(self) -> str:
        """The full key for this case, including both ends where applicable."""
        return "chute.ends/C" if self.limit is None else "post.tether/S/P"


@dataclass(frozen=True)
class Edit:
    """Which decision to check on each side. No line indicates a noise control."""

    cause: str
    before: Run
    after: Run
    site: str = ""
    new_site: str = ""


def _tether(status: str = "pass", *, x: int = 11087, start: int = 0, limit: int = 1234, source: str = "round") -> Run:
    # At the equator 11087 nanodegrees measure 1234.199... mm. One
    # grid step less than 11086 passes even at full precision.
    rows = {
        "crs": "OGC:CRS84",
        "slide": [{"id": "S", "geometry": [[start, 0], [0, 18000]], "posts": ["P"]}],
        "net": [],
        "post": [{"id": "P", "geometry": [x, 0]}, {"id": "Q", "geometry": [90000, 0]}],
    }
    return Run(source, rows, status, limit)


def _chute(
    status: str = "pass",
    *,
    height: int | None = 500,
    depth: int | None = 200,
    wet: bool = False,
    pit: str = "A",
    shift: int = 0,
    omit: str = "",
    reverse: bool = False,
    source: str = "normal",
) -> Run:
    # In the dry, 500 mm above datum less 200 mm of sand just passes.
    # The extra post and any unreferenced pit can be removed.
    chute = {"id": "C", "geometry": [[0, 0, 2000], [20000, 0, height]], "into": pit, "is_wet": wet}
    sand = {"id": "A", "depth": depth, "geometry": _square(shift)}
    chute.pop(omit, None)
    sand.pop(omit, None)
    pits = [sand, {"id": "B", "depth": 150, "geometry": _square(2000)}]
    rows = {
        "crs": "OGC:CRS84",
        "units": {"pit": {"depth": "mm"}},
        "chute": [chute],
        "pit": pits[::-1] if reverse else pits,
        "post": [{"id": "Q", "geometry": [90000, 0]}],
    }
    return Run(source, rows, status)


def _square(offset: int) -> Record:
    return {"shell": [[x + offset, y] for x, y in [(15000, -5000), (25000, -5000), (25000, 5000), (15000, 5000)]]}


def _trials() -> list[Edit]:
    edge = _tether()
    dry = _chute()
    return [
        Edit("Tighten the profile by one mm", edge, _tether("finding", limit=1233), "setting"),
        Edit("Exclude equality", edge, _tether("finding", source="strict"), "declaration"),
        Edit("Compare the full distance", edge, _tether("finding", source="exact"), "declaration"),
        Edit(
            "Move the height read ahead of the no-sand guard",
            _chute("no_comparison", depth=None, height=None),
            _chute("gap", depth=None, height=None, source="guard"),
            "guard",
            "height",
        ),
        Edit("Link to an absent pit", dry, _chute("gap", pit="Z"), "link"),
        Edit("Lose the last height", dry, _chute("gap", height=None), "height"),
        Edit("Raise the chute end by one mm", dry, _chute("finding", height=501), "height"),
        Edit("Lose one mm of sand", dry, _chute("finding", depth=199), "depth"),
        Edit("Run water down the chute", dry, _chute("finding", wet=True), "wet"),
        Edit("Omit the wet flag", dry, _chute("gap", omit="is_wet"), "wet"),
        Edit("Omit the depth", dry, _chute("gap", omit="depth"), "depth"),
        Edit("Omit the pit link", dry, _chute("gap", omit="into"), "link"),
        Edit("Record that there is no sand", dry, _chute("no_comparison", depth=None), "depth"),
        Edit("Shift the pit away from the chute", dry, _chute("no_comparison", shift=10000), "holds"),
        Edit("Move the post east by three grid steps", edge, _tether("finding", x=11090), "distance"),
        Edit("Move the frame start west", edge, _tether("finding", start=-5), "distance"),
        Edit(
            "Relax the profile by one mm",
            _tether("finding", x=11090),
            _tether(x=11090, limit=1235),
            "setting",
        ),
        Edit("Link to shallower sand", dry, _chute("finding", pit="B"), "link"),
        Edit(
            "Move the post west across the exact boundary",
            _tether("finding", source="exact"),
            _tether(x=11085, source="exact"),
            "distance",
        ),
        Edit(
            "Increase the wet height multiplier from two to three",
            _chute(wet=True, height=200),
            _chute("finding", wet=True, height=200, source="triple"),
            "multiplier",
        ),
        Edit("Rename a local", dry, _chute(source="rename")),
        Edit("Move the answer down a line", dry, _chute(source="line")),
        Edit("Reverse pit row order", dry, _chute(reverse=True)),
    ]


def _variant(text: str, variant: str) -> str:
    """Edit the private copy only. Adapt examples when an edge moves."""
    if variant in {"round", "strict"}:
        text = text.replace(", exact=True", "").replace(".exact()", "").replace(", { exact: true }", "")
        text = text.replace(".within(mm(0.2))", "").replace("1.4997", "1.4990")
        if variant == "strict":
            return (
                text.replace("AtMost", "Below")
                .replace("atMost", "below")
                .replace("1.5003", "1.5000")
                .replace("1500.3", "1500.0")
            )
        return text.replace("1.5003", "1.5010").replace("1500.3", "1501.0")
    lines = text.splitlines(keepends=True)
    if variant == "rename":
        for i in range(_index(lines, "height"), _index(lines, "answer") + 1):
            lines[i] = re.sub(r"\bheight\b", "rise", lines[i])
    if variant == "line":
        lines.insert(_index(lines, "answer"), "\n")
    if variant == "guard":
        height = lines.pop(_index(lines, "height"))
        lines.insert(_index(lines, "guard"), height)
    if variant == "triple":
        i = _index(lines, "multiplier")
        lines[i] = lines[i].replace("2", "3")
        # The 300 mm wet example now reads 900 - 200 = 700 mm.
        i = next(i for i, line in enumerate(lines) if "Fast with water" in line)
        lines[i] = lines[i].replace("400", "700")
    return "".join(lines)


def _index(lines: list[str], site: str) -> int:
    matches = {
        "declaration": "max_tether_mm",
        "distance": "frame.start()",
        "link": "chute.into",
        "depth": "pit.depth",
        "guard": ("depth is None", "depth === null", "Some(depth)"),
        "height": "chute.geometry",
        "wet": ("chute.is_wet", "chute.isWet"),
        "multiplier": ("height *", "height.times"),
        "holds": "pit.holds",
        "answer": ("height - depth", "height.minus"),
    }
    patterns = matches[site]
    needles = (patterns,) if isinstance(patterns, str) else patterns
    indexes = [i for i, line in enumerate(lines) if any(needle in line for needle in needles)]
    if len(indexes) != 1:
        raise ValueError(f"Expected one {site} line in the fixture. Found {indexes}")
    return indexes[0]


def _source(root: Path, lang: str, run: Run) -> tuple[Path, str]:
    stem = run.key.split("/")[0].replace(".", "_")
    path = RULES / f"{stem}.{lang}"
    return path, _variant((root / path).read_text(encoding="utf-8"), run.source)


def _expected(root: Path, lang: str, run: Run, site: str) -> tuple[str, int] | None:
    if not site:
        return None
    if site == "setting":
        return "profile.toml", 3
    path, text = _source(root, lang, run)
    return path.name, _index(text.splitlines(), site) + 1


@contextmanager
def _scratch(root: Path) -> Iterator[None]:
    """A private Cargo workspace so the selected Rust crate sees each edit."""
    with tempfile.TemporaryDirectory(prefix="park_") as tmp:
        work = Path(tmp)
        files = subprocess.check_output(
            [
                "git",
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
                "--",
                "*.rs",
                "*.md",
                "*.toml",
                "Cargo.lock",
            ]
        )
        for name in files.decode().split("\0"):
            path = Path(name)
            if not name or path.parts[0] == "docs" or not path.is_file():
                continue
            (work / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, work / path)
        for name in ("Makefile", "tsconfig.json", "package.json", "package-lock.json"):
            shutil.copy2(name, work / name)
        for name in ("typescript", "node_modules"):
            if (root / name).is_dir():
                (work / name).symlink_to(root / name, target_is_directory=True)
        # The two rules use no custom measurements. Keep Cargo's workspace
        # and lock file intact, but leave that crate outside the rule folder.
        (work / PARK / "measures").rename(work / PARK / "unused")
        cargo = work / "Cargo.toml"
        cargo.write_text(cargo.read_text().replace("tests/park/measures", "tests/park/unused"))
        schema = work / PARK / "schema.toml"
        schema.write_text(schema.read_text().split("[measure.")[0])
        registry = work / PARK / "lib.rs"
        registry.write_text(
            registry.read_text().split("loxodrome_rules::rules!(")[0]
            + "loxodrome_rules::rules!(chute_ends, post_tether);\n}\n"
        )
        os.chdir(work)
        try:
            yield
        finally:
            os.chdir(root)


def _write(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def _record(root: Path, lang: str, run: Run, builds: dict[str, Record], times: dict[str, list[float]]) -> Record:
    from loxodrome.rules.difference.record import capture, compile_rule

    if run.source not in builds:
        file, text = _source(root, lang, run)
        file.write_text(text, encoding="utf-8")
        start = perf_counter()
        builds[run.source] = compile_rule(file, work=Path("target"))
        times["compile"].append(perf_counter() - start)
    rows = Path("park.json")
    _write(rows, run.rows)
    profile = None
    if run.limit is not None:
        profile = Path("profile.toml")
        profile.write_text(
            f'["post.tether"]\nversion = 1\nmax_tether_mm = {run.limit}\nwhy = "The tether must reach the post"\n',
            encoding="utf-8",
        )
    start = perf_counter()
    record = capture(builds[run.source], run.key, rows, profile)
    times["capture"].append(perf_counter() - start)
    return record


def _site(event: Record | None) -> tuple[str, int] | None:
    code = (event or {}).get("code")
    return (Path(code["file"]).name, code["line"]) if code else None


def _score(root: Path, lang: str, trial: Edit, result: Record) -> Record:
    expected = [
        _expected(root, lang, trial.before, trial.site),
        _expected(root, lang, trial.after, trial.new_site or trial.site),
    ]
    step = result["steps"][result["first"]] if result["status"] == "different" else {}
    observed = [_site(step.get(side)) for side in ("before", "after")]
    verdicts = [trial.before.status, trial.after.status]
    right = result["status"] == ("different" if trial.site else "same") and expected == observed
    if step:
        right &= verdicts == [result[side]["status"] for side in ("before", "after")]
    return {
        "cause": trial.cause,
        "verdicts": verdicts,
        "expected": expected,
        "observed": observed,
        "status": result["status"],
        "reason": result["reason"],
        "right": right,
    }


def _measure(root: Path, out: Path, lang: str, replay: bool) -> Record:
    from loxodrome.rules.difference import compare
    from loxodrome.rules.difference.record import load, save
    from loxodrome.rules.difference.view import page

    builds: dict[str, Record] = {}
    scores: dict[str, Record] = {}
    times: dict[str, list[float]] = {"compile": [], "capture": [], "compare": [], "page": []}
    for number, trial in enumerate(_trials(), 1):
        name = f"{number:02d}"
        evidence = out / "evidence" / lang / name
        public = out / lang / name
        evidence.mkdir(parents=True, exist_ok=True)
        public.mkdir(parents=True, exist_ok=True)
        records = []
        for side, run in (("before", trial.before), ("after", trial.after)):
            path = evidence / f"{side}.rec"
            record = load(path) if replay else _record(root, lang, run, builds, times)
            if not replay:
                save(path, record)
            else:
                source = record["build"]["sources"][record["build"]["main"]]
                if source != _source(root, lang, run)[1] or run.rows != json.loads(record["rows"]):
                    raise ValueError(f"Fixture changed for {path}. Run again without --replay.")
            if (actual := record["evidence"]["status"]) != run.status:
                raise ValueError(f"{lang}/{name}/{side} expected {run.status}, got {actual}. Inspect {path}")
            _write(public / f"{side}.json", record["report"])
            records.append(record)
        start = perf_counter()
        result = compare(records[0], records[1])
        times["compare"].append(perf_counter() - start)
        start = perf_counter()
        html = page(result)
        times["page"].append(perf_counter() - start)
        (public / "page.html").write_text(html, encoding="utf-8")
        _write(evidence / "comparison.json", result)
        score = scores[name] = _score(root, lang, trial, result)
        print(lang, name, score["status"], "ok" if score["right"] else score["reason"], flush=True)
    return {
        "cases": scores,
        "correct": sum(score["right"] for score in scores.values()),
        "cannot_tell": sum(score["status"] == "cannot tell" for score in scores.values()),
        "seconds": {key: _summary(values) for key, values in times.items() if values},
    }


def _summary(values: list[float]) -> Record:
    return {
        "n": len(values),
        "median": statistics.median(values),
        "p95": sorted(values)[math.ceil(len(values) * 0.95) - 1],
        "samples": values,
    }


def main() -> None:
    """Build each edition once, capture each side and time one comparison per trial."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("target/decision-trials"))
    languages = ("py", "rs", "ts")
    parser.add_argument("--languages", nargs="+", choices=languages, default=languages)
    parser.add_argument("--replay", action="store_true", help="score existing recordings again without compiling")
    args = parser.parse_args()
    root = Path.cwd()
    out = args.out.resolve()
    cpuinfo = Path("/proc/cpuinfo")
    cpu = platform.processor()
    if cpuinfo.exists():
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.partition(":")[2].strip()
                break
    report: Record = {
        "machine": platform.platform(),
        "cpu": cpu,
        "command": ["uv", "run", "--locked", "python", "-m", "bench.decisions", *sys.argv[1:]],
        "p95": "nearest rank",
    }
    with nullcontext() if args.replay else _scratch(root):
        for lang in args.languages:
            report[lang] = result = _measure(root, out, lang, args.replay)
            _write(out / ("scores-replay.json" if args.replay else "scores.json"), report)
            print(lang, result["correct"], "correct,", result["cannot_tell"], "uncertain")
            for name, row in result["seconds"].items():
                print(name, row["n"], "runs in seconds, median", round(row["median"], 5), "p95", round(row["p95"], 5))


if __name__ == "__main__":
    main()
