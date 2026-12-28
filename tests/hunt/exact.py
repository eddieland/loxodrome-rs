"""Try to pass on the wrong side of an edge, before and after drawing."""

from math import sqrt

from loxodrome.rules.load import Loaded

from . import earth
from .check import CRS, PARK
from .hosts import OUT, hosts, load


def probe(name: str, sense: str, low: int, high: int | None = None) -> Loaded:
    """A whole survey height divided by 100 gives a known reading on any grid."""
    names = '"edge_mm"' if high is None else '"edge_mm", "top_mm"'
    setting = f"edge_mm = {low}"
    if high is not None:
        setting += f'\nnumbers = {{ top_mm = {{ value = {high}, why = "High end" }} }}'
    # Exercise both the default and an explicit choice in the file.
    if name in ("minimum", "aboveedge", "upper"):
        setting += '\ncomparison = { edge_mm = "exact" }'
    if high is not None:
        pairs = [(low * 100, low * 100 + 30), (high * 100, high * 100 - 30)]
    else:
        step = 30 if sense in ("AtMost", "Below") else -30
        good = low * 100 if sense.startswith("At") else low * 100 - step
        pairs = [(good, good + step)]
    return load(
        name,
        f'''from loxodrome.rules import {sense}, Example, Length, Measured, draw, fails, mm, rule
from tests.park.kinds import Chute

@rule("hunt.{name}", version=1, limit={sense}({names}, Length))
def hunt_{name}(chute: Chute) -> Measured:
    """Check a hundredth of the surveyed height."""
    return Measured(chute.geometry.height_at(chute.start()) * 0.01)

def _chute(h):
    return draw(Chute, "C", geometry=[(0, 0, mm(h)), (1, 0, mm(h))])

EXAMPLES = [
    e for good, bad in {pairs} for e in (
        Example(str(good), [_chute(good)]),
        Example(str(bad), [_chute(bad)], fails("C", mm(bad / 100), at=(0, 0))),
    )
]
''',
        setting,
    )


def check(long: bool) -> None:
    """Check each sense and both ends of a band at hundredth-millimetre steps."""
    OUT.mkdir(exist_ok=True, parents=True)
    rules = [
        probe("maximum", "AtMost", 1500),
        probe("minimum", "AtLeast", 1500),
        probe("belowedge", "Below", 1500),
        probe("aboveedge", "Above", 1500),
        probe("lower", "Band", 1500, 2000),
        probe("upper", "Band", 1000, 1500),
    ]
    heights = range(149950, 150051)
    with hosts(long, rules) as h:
        answers = h.compare(
            dict(
                crs=CRS,
                chute=[dict(id=str(z), geometry=[[-5000, z, z], [5000, z, z]]) for z in heights],
            )
        )
        assert len(answers) == len(rules) * len(heights)
        for z in heights:
            # Compare integers. Never call the engine to decide the expected side.
            for name, fails in [
                ("maximum", z > 150000),
                ("minimum", z < 150000),
                ("belowedge", z >= 150000),
                ("aboveedge", z <= 150000),
                ("lower", 150000 < z < 200000),
                ("upper", 100000 < z < 150000),
            ]:
                key = f"hunt.{name}/{z}"
                expected = ("finding", key, z / 100, "mm", None) if fails else ("pass", key)
                assert answers[expected] == 1, (expected, [a for a in answers if a[1] == key])
    print(f"Checked {len(answers)} comparisons within half a millimetre of 1500 mm")


def drawings(long: bool) -> None:
    """Turn a tether at four homes. Compare the endpoints on the submitted grid."""
    lengths = (1499600, 1499970, 1500000, 1500030, 1500300, 1500500)
    homes = [(0, 0), (135000000000, -67000000000), (-180000000000, 0), (0, 90000000000)]
    total = 0
    with hosts(long, [PARK.rule("post.tether")]) as h:
        for start in homes:
            points = {
                f"{um}-{angle}": earth.draw(start, angle, um, 0)
                for um in lengths
                for angle in range(0, 360, 1 if long or um == 1500000 else 45)
            }
            posts = [dict(id=key, geometry=point) for key, point in points.items()]
            slide = dict(id="S", geometry=[start, earth.draw(start, 0, 0, 2000000)], posts=list(points))
            answers = h.compare(dict(crs=CRS, slide=[slide], post=posts, net=[]))
            assert len(answers) == len(posts)
            for name, point in points.items():
                x, y = earth.project(start, point)
                key = f"post.tether/S/{name}"
                # Decide the side before taking a square root or changing units.
                squared = x * x + y * y
                failed = ("finding", key, sqrt(squared) / 1000, "mm", None)
                expected = failed if squared > 1500000**2 else ("pass", key)
                assert answers[expected] == 1, (start, expected, [a for a in answers if a[1] == key])
            total += len(posts)
    print(f"Checked {total} tethers, including 1500 mm turned through every whole degree at four homes")
