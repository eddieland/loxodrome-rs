from cases import BAD, GAP, O, R, Sketch
from kinds import Buildings
from loxodrome.rules import AtMost, Example, Measured, NoVerdict, fails, rule
from loxodrome.rules.rule import Expected
from plan import area_m2, overlap


@rule("trial.os01", version=1, limit=AtMost("max_violations"))
def os01(pair: Buildings) -> Measured:
    """Report overlap (1) and severe overlap (2) between unlayered buildings."""
    a, b = pair.first, pair.second
    if a.layer is not None or b.layer is not None:
        raise NoVerdict("missing_value", "unlayered pair")
    if not a.valid or not b.valid:
        raise NoVerdict("missing_value", "valid polygons")
    common = overlap(a, b)
    if common <= 0:
        return Measured(0)
    if 10 * common > min(area_m2(a), area_m2(b)):
        return Measured(2)
    return Measured(1)


def _buildings(name: str, x: float | None, *expect: Expected, layer: int | None = None, width: int = 4) -> Example:
    s = Sketch()
    east = x + width if x is not None else None
    return s.case(
        name,
        Buildings,
        *expect,
        first=s.polygon(R, layer=layer),
        second=s.polygon([(x, 0), (east, 0), (east, 4), (x, 4)]),
    )


EXAMPLES = [
    _buildings("G Touch only", 4),
    _buildings("B Severe", 3, fails("Q", 2, at=O)),
    _buildings("M Missing x", None, GAP),
    _buildings("Explicit zero layer", 3, GAP, layer=0),
    _buildings("Narrow sliver", 3.9, BAD),
    _buildings("Smaller footprint sets severity", 3.75, fails("Q", 2, at=O), width=1),
    _buildings("Coincident footprints", 0, fails("Q", 2, at=O)),
    _buildings("Exactly one tenth", 3.6, BAD),
]
