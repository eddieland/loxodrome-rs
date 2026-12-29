"""Run unchanged modules. Keep each comparison occurrence, including passes."""

from __future__ import annotations

import gzip
import json
import random
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from geographiclib.geodesic import Geodesic

out = Path(__file__).parent
target = Path("target")
judge = target / "rounding-src/target/debug/lox-judge"
OFFSETS = [-600, -500, -300, -160, -60, -30, -1, 0, 1, 30, 60, 160, 300, 500, 600]


def random_map(lat: int, seed: int) -> tuple[Path, dict[str, list[Any]]]:
    """Generate isolated groups and keep the signed design offsets."""
    rng = random.Random(2812 + seed + lat)
    rows = dict(crs="OGC:CRS84", post=[], slide=[], chute=[], pit=[], net=[], corner=[])
    rows["units"] = {"net": {"tested_with": "kg"}, "pit": {"depth": "mm"}}
    side = random.Random(seed + lat * 17)
    intended = {}
    for i, d in enumerate(OFFSETS * 4):
        lon = 17 + i * 0.01
        a, b = f"a{i}", f"b{i}"
        az = rng.random() * 360

        def pin(bearing: float, length: float, lon: float = lon) -> list[int]:
            p = Geodesic.WGS84.Direct(lat, lon, bearing, length)
            return [round(p["lon2"] * 1e9), round(p["lat2"] * 1e9)]

        start = [round(lon * 1e9), lat * 10**9]
        end = pin(az, 1 + d / 1e6)
        rows["post"].extend([dict(id=a, geometry=start, age_group="all"), dict(id=b, geometry=end, age_group="all")])
        intended[f"post.pair/{a}@{b}"] = [d, start, end]
        if i % 5 == 0:
            top = 2000 + rng.choice([-1, 0, 1])
            foot = 300 + rng.choice([-1, 0, 1])
            rows["net"].append(
                dict(
                    id="n" + a,
                    geometry=[start, pin(az - 90, 2)],
                    posts=[a],
                    age_group="all",
                    corner=None,
                    tested_with=200 + side.choice(OFFSETS) / 1000,
                )
            )
            rows["pit"].append(
                dict(
                    id="p" + a,
                    depth=side.uniform(0, 600),
                    geometry={"shell": [start, pin(az, 3 + side.choice(OFFSETS) / 1e6), pin(az + 60, 2)]},
                )
            )
            # Fractional crossing on a one-mm slope at one of three thresholds.
            z = side.choice([1000, 1500, 2999])
            rows["chute"].append(
                dict(
                    id="x" + a,
                    geometry=[pin(az + 180, 1) + [z], pin(az, 1) + [z + 1]],
                    staffed=False,
                    has_rail=False,
                    is_wet=True,
                )
            )
            rows["chute"].append(
                dict(
                    id="y" + a,
                    geometry=[pin(az - 90, 1) + [0], pin(az + 90, 1) + [0]],
                    staffed=False,
                    has_rail=False,
                    is_wet=False,
                )
            )
            rows["chute"].append(
                dict(
                    id="c" + a,
                    geometry=[start + [top], pin(az, 2) + [foot]],
                    staffed=False,
                    has_rail=False,
                    is_wet=False,
                )
            )
            rows["slide"].append(dict(id="s" + a, geometry=[start, pin(az + 90, 2)], posts=[b], age_group="all"))
    path = target / f"random-{lat}-{seed}.json"
    path.write_text(json.dumps(rows))
    return path, intended


def run(
    package: str,
    layout: Path,
    modules: list[Path],
    path: Path,
    profile: Path | None = None,
    details: dict[str, Any] | None = None,
) -> tuple[list[list[Any]], dict[str, int], list[dict[str, Any]]]:
    """Collect each comparison and cross-check reported keys."""
    options = ["--profile", profile] if profile else []
    cmd = [judge, "--record-passes", *options, layout, path, *modules]
    result = subprocess.run(cmd, capture_output=True, text=True)
    lines = result.stderr.splitlines()
    assert result.stdout, lines[-4:]
    report = json.loads(result.stdout)
    assert not report["problems"], report["problems"]
    if details is not None:
        for part in (report, report["tried"]):
            for rule in part.get("builds", {}):
                details[rule] = dict(trial=part is report["tried"], map_calls=0, changes=None)
    if package != "review" and path.name.startswith("random-"):
        assert not any(f["rule"].startswith("schema.") for f in report["findings"]), report["findings"][:2]
    stopped = [s for p in (report, report["tried"]) for s in p["stopped"]]
    if stopped and package != "fault":
        raise ValueError(stopped)
    trace = [json.loads(line[6:]) for line in lines if line.startswith("TRACE ")]
    if stopped and package == "fault":
        return [], {"discarded": len(trace)}, stopped
    stats = Counter("example" if row[0] else row[-1] for row in trace)
    parts = [report, report["tried"]]
    for kind, field in [("P", "passed"), ("F", "findings")]:
        reported = Counter(
            k if kind == "P" else k["key"]
            for p in parts
            for k in p[field]
            if kind == "P" or not k["rule"].startswith("schema.")
        )
        assert reported == Counter(row[1] for row in trace if not row[0] and row[-1] == kind)
    stats.update(
        {
            "all_gaps": sum(len(p["gaps"]) for p in parts),
            "missing_tables": sum(len(p.get("missing_tables", {})) for p in parts),
        }
    )
    return trace, dict(stats), stopped


def main() -> None:
    """Run the experiment from the checkout root."""
    logs = {}
    with gzip.GzipFile(out / "observations.jsonl.gz", "wb", mtime=0) as stream:

        def save(record: list[Any]) -> None:
            stream.write((json.dumps(record, separators=(",", ":")) + "\n").encode())

        for package in ["park", "frozen"]:
            root = Path("tests") / package
            folder = target / "rounding" / package
            layout = folder / "schema.json"
            modules = [folder / (p.name + ".wasm") for p in sorted((root / "rules").glob("*.py"))]
            assert all(p.exists() for p in modules), [p for p in modules if not p.exists()]
            cases = [(p, {}, None) for p in sorted((root if package == "park" else root / "data").glob("*.json"))]
            if package == "park":
                modules.append(root / "measures/park-measures.wasm")
                cases.extend((root / "three.json", {}, root / p) for p in ["room.toml", "room-unknown.toml"])
                for p in sorted((root / "rules").glob("*.toml")):
                    if not p.with_suffix(".py").exists():
                        lang = "ts" if p.with_suffix(".ts").exists() else "rs"
                        module = target / f"{p.stem}.{lang}.wasm"
                        for sample, (path, _, _) in enumerate(
                            [(root / "three.json", {}, None), (random_map(0, 0)[0], {}, None)]
                        ):
                            trace, stats, stops = run("fault", layout, [module], path)
                            logs[p.stem + "/" + path.stem] = [stats, stops]
                            for drawn, key, slots, ends, bound, actual in trace:
                                if drawn and sample:
                                    continue
                                save(
                                    [
                                        "park/" + ("examples" if drawn else path.stem),
                                        key,
                                        slots,
                                        ends,
                                        bound,
                                        actual,
                                        None,
                                    ]
                                )
            cases.extend((*random_map(lat, seed), None) for lat in (0, 60, 89) for seed in range(2))
            for i, (path, intended, profile) in enumerate(cases):
                name = package + "/" + (profile or path).stem
                trace, stats, _ = run(package, layout, modules, path, profile)
                logs[name] = stats
                print(name, stats, flush=True)
                for drawn, key, slots, ends, bound, actual in trace:
                    if drawn and i:
                        continue
                    save(
                        [
                            package + "/examples" if drawn else name,
                            key,
                            slots,
                            ends,
                            bound,
                            actual,
                            None if drawn else intended.get(key),
                        ]
                    )
                if intended:
                    assert Counter(
                        row[1] for row in trace if not row[0] and row[1].startswith("post.pair/")
                    ) == Counter(intended.keys())
    (out / "inventory.json").write_text(json.dumps(logs, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
