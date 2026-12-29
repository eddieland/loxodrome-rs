"""Try one consequential edit together with one harmless edit, in both orders.

From a checkout, run `uv run --locked python -m bench.decision_pairs`.
Repeat with --replay to compare saved records again. Each trial declares the
answer before compilation and checks the verdict with each edit in isolation.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from bench.decisions import PARK, RULES, Record, _chute, _scratch, _summary, _variant, _write


@dataclass(frozen=True)
class _Case:
    family: str
    key: str
    line: tuple[str, ...]
    reading: Record
    draw: Callable[[int, bool, bool], Record]


def _steep(i: int, cause: bool, noise: bool) -> Record:
    # At the equator 18000 nanodegrees span 2003.75 mm. Either end
    # alone can exceed 700 mm/m. The other end always stays below it.
    heights = [999 - 11 * i if noise else 1000, 0, 1500 + 21 * i if cause else 1000]
    if i % 2:
        heights.reverse()
    points = [[j * 18000, 0, h] for j, h in enumerate(heights)]
    return {"crs": "OGC:CRS84", "chute": [{"id": "C", "geometry": points}]}


def _run(i: int, cause: bool, noise: bool) -> Record:
    # The reading at the other end changes but still passes its own limit.
    if i % 2:
        start, end = 2001 + i if cause else 1800, 300 - (i + 1) * noise
    else:
        start, end = 1800 - (i + 1) * noise, 301 + i if cause else 300
    chute = {"id": "C", "geometry": [[0, 0, start], [18000, 0, end]], "staffed": False, "has_rail": False}
    return {"crs": "OGC:CRS84", "chute": [chute]}


def _sand(i: int, cause: bool, noise: bool) -> Record:
    # A 50 mm change breaches the 300 mm limit even if the other
    # field offsets it by up to 20 mm. Undoing the offset never helps.
    height = 500 + (50 * cause if i % 2 else -(i + 1) * noise)
    depth = 200 + ((i + 1) * noise if i % 2 else -50 * cause)
    return _ends(height, depth, wet=False)


def _wet(i: int, cause: bool, noise: bool) -> Record:
    # Both edits are to the source. 2h - 200 <= 300 < 3h - 200.
    return _ends(200 + i, 200, wet=True)


def _ends(height: int, depth: int, *, wet: bool) -> Record:
    rows = _chute(height=height, depth=depth, wet=wet).rows
    rows.pop("post")
    rows["pit"].pop()
    return rows


def _room(i: int, cause: bool, noise: bool) -> Record:
    # The perpendicular foot stays on the slide. Moving the far endpoint
    # lengthwise cannot change clearance. Move the post closer by 332 mm.
    y = 15000 + i * 50
    return {
        "crs": "OGC:CRS84",
        "slide": [{"id": "C", "geometry": [[-9000, y], [12000 if noise else 9000, y]], "posts": ["Q"]}],
        "post": [{"id": "P", "geometry": [0, 3000 if cause else 0]}, {"id": "Q", "geometry": [90000, 0]}],
        "net": [],
    }


def _bare(i: int, cause: bool, noise: bool) -> Record:
    # Both lengths give six marks. Only moving the chute away from
    # the post loses coverage at marks zero and one.
    y = 12000 + 100 * i if cause else 0
    end = 46000 + (i + 1) * 200 * noise
    return {
        "crs": "OGC:CRS84",
        "chute": [{"id": "C", "geometry": [[0, y, None], [end, y, None]]}],
        "post": [{"id": "P", "geometry": [4500, 0]}],
    }


def _gap(i: int, cause: bool, noise: bool) -> Record:
    # Only one parallel net ends more than a metre from the slide.
    offsets = [7000 - 10 * i if noise else 8000, -10000 - 100 * i if cause else -8000]
    if i % 2:
        offsets.reverse()
    return {
        "crs": "OGC:CRS84",
        "slide": [{"id": "S", "geometry": [[0, 0], [18000, 0]], "posts": ["P"]}],
        "net": [{"id": name, "geometry": [[0, y], [18000, y]], "posts": ["P"]} for name, y in zip("AZ", offsets)],
        "post": [{"id": "P", "geometry": [0, 0]}],
    }


def _height(x: int) -> Record:
    return {"op": "geometry_height", "at": {"lon_ndeg": x}}


def _cases(lang: str, i: int) -> Iterator[_Case]:
    yield _Case(
        "steep", "chute.steep/C", ("abs(chute.", "let fall =", "const fall ="), _height(0 if i % 2 else 36000), _steep
    )
    yield _Case(
        "run", "chute.run/C", ("chute.start()" if i % 2 else "chute.end()",), _height(0 if i % 2 else 18000), _run
    )
    if i % 2:
        yield _Case("sand", "chute.ends/C", ("chute.geometry",), _height(20000), _sand)
    else:
        yield _Case("sand", "chute.ends/C", ("pit.depth",), {"op": "number_of", "property": "depth"}, _sand)
    yield _Case("wet", "chute.ends/C", ("height = height",), {"op": "f64.mul"}, _wet)
    yield _Case(
        "room",
        "post.room/P@C",
        ("return post.distance", "let room = measured"),
        {"op": "thing_distance", "other": "C"},
        _room,
    )
    yield _Case("bare", "chute.bare/C", ("posts = near", "Some(posts) = near"), {"op": "near_place_if_covered"}, _bare)
    if lang == "py":  # Only the Python park has slide.gap.
        yield _Case(
            "gap",
            "slide.gap/S",
            ("gap = place.distance",),
            {"op": "distance_to_thing", "other": "A" if i % 2 else "Z"},
            _gap,
        )


def _listing(root: Path, lang: str, case: _Case, cause: bool, noise: bool) -> tuple[Path, str]:
    path = RULES / (case.key.partition("/")[0].replace(".", "_") + "." + lang)
    text = (root / path).read_text(encoding="utf-8")
    if case.family == "wet":
        if cause:
            text = _variant(text, "triple")
        # The changed guard precedes the changed multiplier. Both
        # values of the guard stay false for all maps and examples.
        factor = 5 if noise else 4
        marker, guard = {
            "py": ("    if chute.is_wet:", f"    if height * {factor} < mm(10):\n        return Measured.nothing()\n"),
            "rs": ("  if chute.is_wet()", f"  if height * {factor}.0 < mm(10.0) {{ return nothing(); }}\n"),
            "ts": ("    if (chute.isWet)", f"    if (height.times({factor}) < mm(10)) return null;\n"),
        }[lang]
        text = text.replace(marker, guard + ("\n" if noise else "") + marker)
    if case.family == "room":
        # Two identical reads in the callback. The first only guards.
        if lang == "py":
            text = text.replace("Measured(post.distance_to(frame)).at", "Measured(_room(post, frame)).at")
            text += """

def _room(post: Post, frame: Frame) -> Length:
    if post.distance_to(frame) < mm(10):
        return mm(10)
    return post.distance_to(frame)
"""
        elif lang == "rs":
            text = text.replace(
                "        let room = measured",
                """        if post.distance_to(frame)? < mm(10.0) {
          return Ok(measured(mm(10.0)));
        }
        let room = measured""",
            )
        else:
            text = text.replace("value: post.distanceTo(frame), at:", "value: room(post, frame), at:")
            text += """
function room(post: Post, frame: Frame): Length {
  if (post.distanceTo(frame) < mm(10)) return mm(10);
  return post.distanceTo(frame);
}
"""
    return path, text


def _record(
    path: Path, file: Path, text: str, key: str, rows: Record, builds: dict[str, Record], replay: bool
) -> Record:
    from loxodrome.rules.difference.record import capture, compile_rule, load, save

    if replay:
        record = load(path)
        build = record["build"]
        if record["key"] != key or json.loads(record["rows"]) != rows or build["sources"][build["main"]] != text:
            raise ValueError(f"The fixture for {path} changed. Run again without --replay.")
        return record
    if text not in builds:
        file.write_text(text, encoding="utf-8")
        builds[text] = compile_rule(file, work=Path("target"))
    park = Path("park.json")
    _write(park, rows)
    record = capture(builds[text], key, park)
    save(path, record)
    return record


def _identity(event: Record, fields: Record) -> Record:
    return {k: _identity(event.get(k) or {}, v) if isinstance(v, dict) else event.get(k) for k, v in fields.items()}


def _measure(root: Path, out: Path, lang: str, replay: bool) -> Record:
    from loxodrome.rules.difference import compare

    builds: dict[str, Record] = {}
    scores: Record = {}
    samples: list[float] = []
    for i in range(20):
        for case in _cases(lang, i):
            name = f"{case.family}-{i:02}"
            directory = out / lang / name
            directory.mkdir(parents=True, exist_ok=True)
            originals, expected = [], []
            inputs = set()
            for which, cause, noise in (
                ("before", False, False),
                ("cause", True, False),
                ("noise", False, True),
                ("after", True, True),
            ):
                file, text = _listing(root, lang, case, cause, noise)
                lines = [
                    n for n, line in enumerate(text.splitlines(), 1) if any(needle in line for needle in case.line)
                ]
                if len(lines) != 1:
                    raise ValueError(f"{file} has {len(lines)} lines matching {case.line}")
                rows = case.draw(i, cause, noise)
                inputs.add((text, json.dumps(rows, sort_keys=True)))
                path = directory / f"{which}.rec"
                record = _record(path, file, text, case.key, rows, builds, replay)
                verdict = "finding" if cause else "pass"
                if (actual := record["evidence"]["status"]) != verdict:
                    raise ValueError(f"{path} expected {verdict}, got {actual}")
                if which in ("before", "after"):
                    originals.append(record)
                    expected.append({"file": file.name, "line": lines[0], "status": verdict, **case.reading})
            if len(inputs) != 4:
                raise ValueError(f"Missing an edit in {lang}/{name}")
            # Both directions, balanced across early and late decoys.
            if i % 4 >= 2:
                originals.reverse()
                expected.reverse()
            start = perf_counter()
            result = compare(*originals)
            samples.append(perf_counter() - start)
            observed = []
            if result["status"] == "different":
                step = result["steps"][result["first"]]
                for side in ("before", "after"):
                    event = step[side]
                    code = event["code"]
                    observed.append(
                        {
                            "file": Path(code["file"]).name,
                            "line": code["line"],
                            "status": result[side]["status"],
                            **_identity(event, case.reading),
                        }
                    )
            score = "cannot tell" if result["status"] == "cannot tell" else "right" if observed == expected else "wrong"
            scores[name] = {"score": score, "expected": expected, "observed": observed, "reason": result["reason"]}
            print(lang, name, score, result["reason"], flush=True)
    return {"cases": scores, **_counts(scores, samples)}


def _counts(scores: Record, samples: list[float]) -> Record:
    return {
        **{label: sum(x["score"] == label for x in scores.values()) for label in ("right", "wrong", "cannot tell")},
        "wrong_line": sum(
            any((a["file"], a["line"]) != (b["file"], b["line"]) for a, b in zip(x["expected"], x["observed"]))
            for x in scores.values()
        ),
        "compare_seconds": _summary(samples),
    }


def main() -> None:
    """Compile each edition once and compare each pair once."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("target/decision-pairs"))
    languages = ("py", "rs", "ts")
    parser.add_argument("--languages", nargs="+", choices=languages, default=languages)
    parser.add_argument("--replay", action="store_true", help="compare the saved pairs without compiling")
    args = parser.parse_args()
    root, out = Path.cwd(), args.out.resolve()
    cpuinfo = Path("/proc/cpuinfo")
    model = platform.processor()
    if cpuinfo.exists():
        model = next(
            (s.partition(":")[2].strip() for s in cpuinfo.read_text().splitlines() if s.startswith("model name")), model
        )
    report: Record = {
        "machine": platform.platform(),
        "cpu": model,
        "command": [sys.executable, "-m", "bench.decision_pairs", *sys.argv[1:]],
        "p95": "nearest rank",
    }
    scores: Record = {}
    times: list[float] = []
    with nullcontext() if args.replay else _scratch(root):
        if not args.replay:
            registry = PARK / "lib.rs"
            registry.write_text(
                registry.read_text().replace(
                    "chute_ends, post_tether", "chute_bare, chute_ends, chute_run, chute_steep, post_room"
                )
            )
        for lang in args.languages:
            result = report[lang] = _measure(root, out, lang, args.replay)
            scores.update({f"{lang}/{k}": v for k, v in result["cases"].items()})
            times.extend(result["compare_seconds"]["samples"])
            overall = report["overall"] = _counts(scores, times)
            _write(out / ("scores-replay.json" if args.replay else "scores.json"), report)
    print(overall["right"], "right,", overall["wrong"], "wrong,", overall["cannot tell"], "cannot tell")
    summary = overall["compare_seconds"]
    print(summary["n"], "comparisons in seconds, median", round(summary["median"], 5), "p95", round(summary["p95"], 5))


if __name__ == "__main__":
    main()
