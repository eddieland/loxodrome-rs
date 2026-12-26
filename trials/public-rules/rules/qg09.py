from cases import BAD, XY, O, R, Sketch
from kinds import Coverage
from loxodrome.rules import AtMost, Example, Measured, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import area_m2, overlap


@rule("trial.qg09", version=1, limit=AtMost("max_violations"))
def qg09(row: Coverage) -> Measured:
    """Test each bounded face furnished by the coverage overlay."""
    gap = row.gap
    size = area_m2(gap)
    if size < 0.01 or size > 5:
        return Measured.nothing()
    for mask in row.masks:
        if overlap(mask, gap) >= size:
            return Measured(0)
    return Measured(1)


def _gap(
    name: str,
    *expect: Expected,
    width: float = 2,
    height: float = 2,
    mask: list[XY] | None = None,
    missing: bool = False,
) -> Example:
    s = Sketch()
    masks = [] if mask is None else [s.polygon(mask)]
    if missing:
        return s.case(name, Coverage, *expect, masks=masks)
    x, y = (1, 1) if width == 2 else O
    face = s.polygon([(x, y), (x + width, y), (x + width, y + height), (x, y + height)])
    return s.case(name, Coverage, *expect, gap=face, masks=masks)


EXAMPLES = [
    _gap("G Central hole permitted", mask=[(1, 1), (3, 1), (3, 3), (1, 3)]),
    _gap("B Central hole", BAD),
    _gap("M Polygon unavailable", no_verdict("Q", "missing_link"), missing=True),
    _gap("Lower bound inclusive", BAD, width=0.125, height=0.08),
    _gap("Upper bound inclusive", BAD, width=2.5, height=2),
    _gap("Too small", width=0.125, height=0.079),
    _gap("Too large", width=2.51, height=2),
    _gap("Partial mask", BAD, mask=[(0, 0), (2, 0), (2, 4), (0, 4)]),
    _gap("Strictly larger mask", mask=R),
]
