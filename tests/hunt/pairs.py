"""Judge pairs on either side of the search radius and the longitude cut."""

import json
from collections import Counter
from fractions import Fraction as Q
from math import sqrt
from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.load import Loaded, schema_at

from . import earth as e
from . import park
from . import plane as p
from .check import CRS
from .hosts import OUT, Answers, hosts, load

RADIUS = 1_009_000  # micrometres


def probe(name: str, partner: str) -> Loaded:
    kinds = "Bench" if partner == "Bench" else "Bench, Edging"
    line = "" if partner == "Bench" else ", (x, 1)"
    return load(
        name,
        f'''from loxodrome.rules import AtLeast, Example, Length, Result, check, distance, draw, fails, limit, mm, pairs, rule
from tests.survey.kinds import {kinds}

@rule("hunt.{name}", version=1, each=pairs({kinds}, within=mm(1009)))
def spacing(a: Bench, b: {partner}, min_mm: AtLeast[Length] = limit(exact=True)) -> Result:
    """Check the separation of two neighbours."""
    return check(distance(a, b) >= min_mm)

def other(x):
    return draw({partner}, "Z", [(x, 0){line}])

B = draw(Bench, "B", [(0, 0)])
EXAMPLES = [
    Example("Outside", [B, other(1.1)]),
    Example("Touching", [B, other(0)], fails("B@Z", mm(0), at=(0, 0))),
]
''',
        "min_mm = 1009",
    )


def clearance() -> Loaded:
    return load(
        "clearance",
        '''from loxodrome.rules import Example, Fail, Pass, Result, Skip, distance, draw, fails, mm, pairs, rule
from tests.survey.kinds import Bench, Edging

@rule("hunt.clearance", version=1, each=pairs(Bench, Edging, within=mm(1009)))
def clearance(a: Bench, b: Edging) -> Result:
    """Leave room to walk behind a freestanding bench."""
    gap = distance(a, b)
    if gap == mm(0):
        return Skip("built into the edging")
    return Pass() if gap >= mm(1009) else Fail("no room to walk", at=a)

B = draw(Bench, "B", [(0, 0)])
EXAMPLES = [
    Example("Clear", [B, draw(Edging, "Z", [(2, 0), (2, 1)])]),
    Example("Narrow", [B, draw(Edging, "Z", [(0.5, 0), (0.5, 1)])], fails("B@Z", "no room to walk", at=(0, 0))),
]
''',
    )


def check(long: bool) -> None:
    OUT.mkdir(exist_ok=True, parents=True)
    schema = schema_at(Path("tests/survey"))
    rules = [probe("benches", "Bench"), probe("edging", "Edging"), clearance()]
    with hosts(long, rules, schema=schema, measures=None) as h:
        for path in h.paths:
            assert "near_pair" in json.loads(core.rule_section(path.read_bytes()))["reads"], path
        # The three equatorial separations all round to 1009 mm. At 60°
        # only the second plane puts the other bench inside the circle.
        for left, right in [
            ((-4532, 0), (4531, 0)),
            ((-4532, 0), (4532, 0)),
            ((-4532, 0), (4533, 0)),
            ((-4000, 60000000000), (12454, 60000003756)),
        ]:
            edge = [right, (right[0], right[1] + 3000)]
            forward = sum(v * v for v in e.project(left, right))
            reverse = sum(v * v for v in e.project(right, left))
            to_edge = p.nearest((Q(0), Q(0)), park.drawing(left, edge))[0]
            if left[1]:
                assert reverse < RADIUS**2 < forward
            # Edging A starts at the eastern bench. Its smaller id must
            # never make it the owner of a two-kind pair.
            for west, east in [("B", "Z"), ("Z", "B")]:
                benches = [dict(id=east, geometry=right), dict(id=west, geometry=left)]
                answers = h.compare(dict(crs=CRS, bench=benches, edging=[dict(id="A", geometry=edge)]))
                expected: Answers = Counter()
                for key, squared in [
                    ("hunt.benches/B@Z", min(forward, reverse)),
                    (f"hunt.edging/{west}@A", to_edge),
                    (f"hunt.edging/{east}@A", 0),
                ]:
                    if squared == RADIUS**2:
                        expected["pass", key] += 1
                    elif squared < RADIUS**2:
                        expected["finding", key, sqrt(squared) / 1000, "mm", None] += 1
                expected["skip", f"hunt.clearance/{east}@A", "built into the edging"] += 1
                if to_edge == RADIUS**2:
                    expected["pass", f"hunt.clearance/{west}@A"] += 1
                elif to_edge < RADIUS**2:
                    expected["finding", f"hunt.clearance/{west}@A", "no room to walk"] += 1
                assert answers == expected, (left, right, west, answers, expected)
        # Repeat the two boundary passes with an undrawn partner of
        # each kind. Both become gaps. The known breach at Z survives.
        answers = h.compare(
            dict(
                crs=CRS,
                bench=[dict(id="B", geometry=[-4532, 0]), dict(id="Z", geometry=[4532, 0]), dict(id="M")],
                edging=[dict(id="A", geometry=[[4532, 0], [4532, 3000]]), dict(id="U", geometry=None)],
            )
        )
        assert answers == Counter(
            [
                ("gap", "hunt.benches/B", "missing_value", "M"),
                ("gap", "hunt.benches/Z", "missing_value", "M"),
                ("gap", "hunt.benches/M", "missing_value", "geometry"),
                ("gap", "hunt.edging/B", "missing_value", "U"),
                ("gap", "hunt.edging/M", "missing_value", "geometry"),
                ("finding", "hunt.edging/Z@A", 0, "mm", None),
                ("gap", "hunt.clearance/B", "missing_value", "U"),
                ("gap", "hunt.clearance/M", "missing_value", "geometry"),
                ("gap", "hunt.clearance/Z", "missing_value", "U"),
            ]
        ), answers
        assert h.split_count == h.replayed == h.count
        print(f"Checked one- and two-kind pairs on {h.count} cut maps, including undrawn partners")
