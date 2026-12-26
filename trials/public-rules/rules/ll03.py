from math import floor, sqrt

from cases import GAP, XYZ, O, Sketch
from kinds import Probe
from loxodrome.rules import AtLeast, Example, Measured, NoVerdict, fails, no_verdict, rule
from loxodrome.rules.rule import Expected
from plan import distance


@rule("trial.ll03", version=1, limit=AtLeast("min_separation_um"))
def ll03(query: Probe) -> Measured:
    """Check only the second XY record, with the query occupying the first slot."""
    q = query.sample
    others = query.others
    if len(others) == 0:
        raise NoVerdict("too_short", query)
    other = others[0]
    best = distance(q, other)
    for candidate in others[1:]:
        d = distance(q, candidate)
        if d < best:
            other, best = candidate, d
    dz = q.z_m - other.z_m
    other.name_in_finding()
    return Measured(floor(sqrt(best * best + dz * dz) * 1_000_000))


def _pair(name: str, points: list[XYZ], *expect: Expected) -> Example:
    s = Sketch()
    return s.case(name, Probe, *expect, sample=s.vertex((0, 0, 0)), others=[s.vertex(p) for p in points])


EXAMPLES = [
    _pair("G No retry", [(0.01, 0, 4), (0.02, 0, 0)]),
    _pair("B Close in space", [(0.03, 0, 0)], fails("Q", 30000, at=O)),
    _pair("M No height", [(0.03, 0, None)], GAP),
    _pair("Exactly five centimetres", [(0.03, 0, 0.04)]),
    _pair("Only query", [], no_verdict("Q", "too_short")),
    _pair("Stable tie", [(0, 0, 1), (0, 0, 0)]),
    _pair("No fallback on unknown height", [(0.02, 0, 0), (0.01, 0, None)], GAP),
    _pair("One unit inside", [(0, 0, 0.049999)], fails("Q", 49999, at=O)),
]
