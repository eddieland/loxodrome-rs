"""Check reported binary64 values, kept runs, replay and double rounding."""

from __future__ import annotations

import csv
import json
import random
import subprocess
from contextlib import closing
from pathlib import Path
from statistics import median
from typing import Any

from geographiclib.geodesic import Geodesic
from loxodrome.rules import Length, mm
from loxodrome.rules.keep import open_run, replay
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from example.judge import judge

out = Path(__file__).parent
park = Path("tests/park")
target = Path("target")
module = "post_tether"
use = Use(park, only=park / f"rules/{module}.py")
rows = json.loads((park / "tethers.json").read_text())
rand = random.Random(2812)
for lat in [0, 60, 89]:
    for i in range(40):
        name = f"t{lat}-{i}"
        p = Geodesic.WGS84.Direct(lat, 17, rand.random() * 360, 1.5 + (i - 20) / 50000)
        rows["slide"].append(
            dict(id="s" + name, geometry=[[17 * 10**9, lat * 10**9], [17 * 10**9, lat * 10**9 + 5000]], posts=[name])
        )
        rows["post"].append(dict(id=name, geometry=[round(p["lon2"] * 1e9), round(p["lat2"] * 1e9)]))
path = target / "host-map.json"
path.write_text(json.dumps(rows))
interpreted = judge(use, rows, record_passes=True)
assert not interpreted["stopped"] and not interpreted["gaps"]


def bits(report: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Preserve repeated keys and the exact binary64 count in mm."""
    return sorted(
        [(f["key"], "F", float(f["measured"]).hex()) for f in report["findings"]]
        + [(p["key"], "P", float(p["readings"][0]["measured"]).hex()) for p in report["pass_readings"]]
    )


expected = bits(interpreted)
assert len(expected) == 123
saved = target / "rounding.lox"
with closing(Map.of_rows(use.schema, rows)) as on, closing(Judge(use.schema, use.rule("post.tether"))) as check:
    kept = on.keep(saved, [check], record_passes=True)
assert replay(saved) == kept and bits(kept) == expected
explain = subprocess.check_output([".venv/bin/lox", "explain", "post.tether/S/Q", saved], text=True)
(out / "kept-explain.txt").write_text(explain)
hosts = ["python", "keep", "replay"]
for lang in ("py", "rs", "ts"):
    wasm = (target / "rounding/park" if lang == "py" else target) / f"{module}.{lang}.wasm"
    native = subprocess.run(
        [target / "rounding-src/target/debug/lox-judge", "--record-passes", target / "park.json", path, wasm],
        capture_output=True,
        text=True,
    )
    assert native.returncode == 4, native.stderr[-500:]
    report = json.loads(native.stdout)
    page = json.loads(subprocess.check_output(["node", out / "page.mjs", path, wasm]))
    assert bits(page) == bits(report) == expected
    hosts.extend(["native-" + lang, "page-" + lang])
    if lang == "py":
        trace = [json.loads(line[6:]) for line in native.stderr.splitlines() if line.startswith("TRACE ")]
        readings = sorted((key, answer, slots[0][-2]) for drawn, key, slots, _, _, answer in trace if not drawn)
        with (out / "return.csv").open("w") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow("key result base_um named_mm back_um through_constructor_um rounded_report_um".split())
            errors = [[], [], []]
            for (key, answer, raw), (k, v, h) in zip(readings, expected, strict=True):
                assert (key, answer) == (k, v)
                displayed = float.fromhex(h)
                values = [displayed * 1000, mm(displayed).count("um"), Length.of_base(raw).rounded("mm").count("um")]
                w.writerow([key, answer, raw, displayed, *values])
                for bucket, value in zip(errors, values, strict=True):
                    bucket.append(abs(value - raw))
            summary = [[median(data), max(data)] for data in errors]

# Both rules subtract the same pit depth from surveyed heights.
use = Use(park, only=park / "rules/chute_ends.py")
examples = [299.5004, 299.5006, 299.4999, 0.5005, 300]
survey = dict(
    crs="OGC:CRS84",
    units={"pit": {"depth": "mm"}},
    pit=[
        dict(id="p" + str(i), geometry=dict(shell=[[10000, -10000], [30000, -10000], [20000, 10000]]), depth=x)
        for i, x in enumerate(examples)
    ],
    chute=[
        dict(id=str(i), into="p" + str(i), geometry=[[0, 0, 2400], [20000, 0, 600]], is_wet=False)
        for i in range(len(examples))
    ],
)
with closing(Map.of_rows(use.schema, survey)) as on, closing(Judge(use.schema, use.rule("chute.ends"))) as check:
    check.remember()
    first = check.all(record_passes=True)
    text = (park / "rules/chute_ends.toml").read_text()
    check.lay(file=text + '\n[comparison]\nmax_fall_mm="exact"\n')
    second = check.all(record_passes=True)
    kept = on.keep(saved, [check], record_passes=True)
    assert kept == replay(saved)
    snap = json.loads(open_run(saved).snapshot)
    assert second.findings == kept["findings"]
    assert len(first.findings) == 3 and len(second.findings) == 4
    another = Use(park, only=park / "rules/chute_drops.py")
    with closing(Judge(another.schema, another.rule("chute.drops"))) as other:
        other.lay(file=(park / "rules/chute_drops.toml").read_text() + '\n[comparison]\nmax_drop_mm="exact"\n')
        drops = other.all(record_passes=True)
        assert [round(f["measured"] * 1000) - 1200000 for f in drops.findings] == [
            round(f["measured"] * 1000) for f in second.findings
        ]

x = Length.of_base(1500499.6)
y = mm(1504.6)
assert x.rounded("mm") == mm(1500) and mm(x.count("mm")).rounded("mm") == mm(1501)
assert y.rounded("cm") == mm(1500) and y.rounded("mm").rounded("cm") == mm(1510)
a, b = mm(1500.3), mm(1500.2)
assert b < a and a.rounded("mm") == b.rounded("mm")
assert sorted([a, b]) == [b, a] and sorted([a, b], key=lambda x: x.rounded("mm")) == [a, b]
(out / "hosts.json").write_text(
    json.dumps(
        dict(
            hosts=hosts,
            median_max_um=summary,
            hex_mm=expected,
            snapshot=snap,
            input_mm=examples,
            rounded=first.findings,
            exact=second.findings,
            second_rule=drops.findings,
            report_roundtrip_um=[(s, mm(float.fromhex(s)).count("um")) for _, _, s in expected[:5]],
        ),
        indent=2,
    )
    + "\n"
)
