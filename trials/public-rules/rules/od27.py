from cases import XY, O, Sketch, Y
from kinds import LaneEnd, Seam
from loxodrome.rules import AtLeast, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import distance


@rule("trial.od27", version=1, each=Seam.targets, limit=AtLeast("min_surplus"))
def od27(source: Seam, target: LaneEnd) -> Measured:
    """Count all close edge pairs independently for this target."""
    required = 2 if len(source.targets) == 1 else 1
    matches = 0
    for a in (source.a, source.b):
        for b in (target.a, target.b):
            if distance(a, b) < 0.01:
                matches += 1
    return Measured(matches - required)


def _seam(name: str, ends: list[tuple[XY, XY]], *expect: Expected) -> Example:
    s = Sketch()
    keys = []
    for i, (a, b) in enumerate(ends):
        keys.append(str(i))
        s.rows.append(draw(LaneEnd, str(i), a=s.vertex(a), b=s.vertex(b)))
    return s.case(name, Seam, *expect, a=s.vertex(O), b=s.vertex(Y), targets=keys)


_MISSING = no_verdict("Q", "missing_value")
EXAMPLES = [
    _seam("G Reversed", [(Y, O)]),
    _seam("B One hit", [(O, (0.02, 4))], fails("Q/0", -1, at=O)),
    _seam("M Missing edge", [(O, (None, 4))], _MISSING),
    _seam("One source edge counts twice", [(O, (0.001, 0))]),
    _seam("Strict threshold", [(O, (0.01, 4))], fails("Q/0", -1, at=O)),
    _seam("Count before skip", [(O, (1, 4)), (O, (None, 4))], _MISSING),
    _seam("Independent targets", [(O, (1, 4)), ((1, 0), (1, 4))], fails("Q/1", -1, at=O)),
    # Mixed gap and finding on the same subject is tested in test_maps.py.
]
