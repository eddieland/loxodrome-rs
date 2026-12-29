"""Separate projection, coordinate quantization, plane grid and arithmetic."""

from __future__ import annotations

import csv
import json
import math
import random
from collections import defaultdict
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from statistics import median
from typing import Any

from geographiclib.geodesic import Geodesic
from loxodrome.rules import Length
from loxodrome.rules import core as c
from loxodrome.rules.load import Use
from loxodrome.rules.run import Map
from plane import mp, project

out = Path(__file__).parent
use = Use(Path("tests/park"))
schema = use.schema
section = json.loads(use.rule("chute.bare").said(schema))
section["rule"]["reach"] = dict(count=20000, unit="m", of="Length")
declaration = json.dumps(section)
kinds = {t.__name__: i for i, t in enumerate(schema.kinds)}
rng = random.Random(2812)
cases = []
M = 10**6
N = 10**9


def listing(item: int) -> int:
    """Make a one-element engine list."""
    handle = c.list_new()
    c.list_add(handle, item)
    return handle


def reference(a: mp.matrix, b: mp.matrix, radius: float, z: mp.mpf) -> list[Any]:
    """Calculate values directly from two plane vectors."""
    width = mp.norm(a - b)
    return [
        mp.norm(a),
        z / 2,
        width / 2,
        abs(a[0] * b[1] - a[1] * b[0]) / (2 * M * M),
        mp.degrees(mp.atan2(a[0], a[1])) % 360,
        radius / (2 * width),
        int(mp.norm(a) <= radius),
    ]


def read(
    origin: list[int], pins: list[list[int]], z_mm: int, radius: float, depth: float
) -> tuple[list[float], list[int], float]:
    """Measure one map with the native engine."""
    a, b = pins
    rows = dict(
        crs="OGC:CRS84",
        post=[dict(id="P", geometry=a)],
        units={"pit": {"depth": "mm"}},
        pit=[dict(id="T", depth=depth, geometry={"shell": [origin, a, b]})],
        chute=[dict(id=name, geometry=[origin + [0], point + [z_mm]]) for name, point in zip("AB", pins, strict=True)],
    )
    with closing(Map.of_rows(schema, rows)) as data:
        assert not data.findings, data.findings
        left, right = c.things(kinds["Chute"])
        assert c.id_of(left) == "A"
        rule = c.open_rule(schema.layout, declaration, "", "")
        assert c.judge_begin(rule, left) == 1
        assert c.judge_at(rule, left, 0) == -1
        start, end = c.place_on(left, 0), c.place_on(left, 1)
        distance = c.place_distance(start, end)
        width = c.along_open(0, listing(left), listing(right))
        height = c.along_open(2, listing(left), 0)

        def middle(profile: int) -> float:
            return c.reading_length(c.along_read(profile, 2, c.along_stat(profile, 4, 0) / 2), 0)

        def count(r: float) -> int:
            hits = c.near_place(start, listing(kinds["Post"]), r)
            assert hits >= 0
            return c.list_count(hits)

        actual = [
            distance,
            middle(height),
            middle(width),
            c.area_size(c.things(kinds["Pit"])[0]),
            c.direction_deg(start, end),
            c.along_stat(width, 2, radius / 2),
            count(radius),
            c.number_of(c.things(kinds["Pit"])[0], schema.module.Pit.depth.number),
        ]
        assert all(math.isfinite(x) for x in actual), actual
        near = [count(math.nextafter(distance, -math.inf)), count(distance), count(math.nextafter(distance, math.inf))]
        chord = c.line_length(left)
        c.drop_rule(rule)
        cases.append([rows, radius, [*actual, chord]])
        return actual, near, chord


def samples(lat: int, length: int) -> Iterator[tuple[Any, ...]]:
    """Yield the stages of each synthetic drawing."""
    home = (lat, 17)
    r = length * M
    for i in range(64):
        bearing = rng.randrange(360000) / 1000
        z = mp.mpf(r) + mp.mpf(rng.randrange(-1000000, 1000001)) / 1000
        z_mm = int(mp.floor(z / 1000 + mp.mpf("0.5")))
        scaled = mp.mpf(z_mm * 1000)
        fixed = scaled
        projected, pins, coordinates = [], [], []
        for az in (bearing, bearing + 60):
            p = Geodesic.WGS84.Direct(*home, az, length)
            y, x = p["lat2"], p["lon2"]
            projected.append(project(home, y, x))
            pins.append([round(x * N), round(y * N)])
            coordinates.append(project(home, mp.mpf(pins[-1][1]) / N, mp.mpf(pins[-1][0]) / N))
        grid = [v.apply(mp.nint) for v in coordinates]
        depth = float(z / 1000)
        actual, near, chord = read([17 * N, lat * N], pins, z_mm, r, depth)
        ideal = [r, z / 2, r / 2, mp.sqrt(3) * length**2 / 4, bearing, 0.5, 1]
        stages = [
            ideal,
            reference(*projected, r, scaled),
            reference(*coordinates, r, scaled),
            reference(*grid, r, fixed),
            actual,
        ]
        product = mp.mpf(depth * 1000)
        for stage, value in zip(stages[:4], (z, product, product, mp.floor(product + mp.mpf("0.5"))), strict=True):
            stage.append(value)
        yield i, pins, stages, near, chord


def main() -> None:
    """Run the experiment from the checkout root."""
    buckets = defaultdict(list)
    metrics = ["distance_um", "height_um", "width_um", "area_m2", "angle_deg", "share", "count", "depth_um"]
    with (out / "stages.csv").open("w") as raw, (out / "radius.csv").open("w") as radii:
        w = csv.writer(raw, lineterminator="\n")
        n = csv.writer(radii, lineterminator="\n")
        n.writerow("lat m sample first_lon first_lat second_lon second_lat below at above chord_um".split())
        w.writerow("lat m sample metric target projection_or_scale ndeg grid measured rule_round limit double".split())
        for lat in [0, 60, 89]:
            for length in [1, 100, 20000]:
                for i, pins, stages, near, chord in samples(lat, length):
                    n.writerow([lat, length, i, *pins[0], *pins[1], *near, chord])
                    buckets[lat, length, "chord_um", "overall"].append(abs(chord - length * M))
                    for metric, values in zip(metrics, zip(*stages, strict=True), strict=True):
                        x = values[-1]
                        if metric.endswith("_um"):
                            # Optional manual mm before a cm limit.
                            q = Length.of_base(x)
                            manual = q.rounded("mm").count("um")
                            values += (manual, q.rounded("cm").count("um"), q.rounded("mm").rounded("cm").count("um"))
                        elif metric == "angle_deg":
                            angle = schema.module.Angle(x, "deg")
                            values += (
                                angle.count("deg"),
                                angle.rounded("deg").count("deg"),
                                angle.rounded("deg").count("deg"),
                            )
                        elif metric in ("area_m2", "share"):
                            values += (round(x * 100) / 100,) * 3
                        else:
                            values += (x,) * 3
                        w.writerow(
                            [lat, length, i, metric, *[mp.nstr(v, 23) for v in values], *([""] * (8 - len(values)))]
                        )
                        for step, j, k in [
                            ("projection_or_scale", 1, 0),
                            ("ndeg", 2, 1),
                            ("grid", 3, 2),
                            ("arithmetic", 4, 3),
                            ("overall", 4, 0),
                            ("manual_mm", 5, 4),
                            ("limit_cm", 6, 4),
                            ("twice_vs_once", 7, 6),
                        ]:
                            if not metric.endswith("_um") and j >= 5:
                                step = ["manual", "limit", "twice_vs_once"][j - 5]
                            delta = abs(mp.mpf(values[j]) - values[k])
                            if metric == "angle_deg":
                                delta = min(delta, 360 - delta)
                            buckets[lat, length, metric, step].append(float(delta))
    with (out / "errors.csv").open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("lat m metric step n median_abs max_abs".split())
        for key, values in buckets.items():
            w.writerow([*key, len(values), median(values), max(values)])


if __name__ == "__main__":
    main()
    Path("target/probes.json").write_text(
        json.dumps(
            dict(
                schema=schema.layout,
                declaration=declaration,
                kinds=kinds,
                depth=schema.module.Pit.depth.number,
                cases=cases,
            )
        )
    )
