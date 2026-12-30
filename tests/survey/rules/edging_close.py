from loxodrome.rules import (
    AtLeast,
    Example,
    Length,
    Measured,
    draw,
    emit,
    fails,
    meters,
    mm,
    near,
    nearest_gap,
    no_verdict,
    rule,
)

from tests.survey.kinds import Edging


@rule("edging.close", version=1, limit=AtLeast("min_apart_mm", Length), reach=meters(5), horizon=meters(5))
def edging_close(edging: Edging) -> Measured:
    """Leave room between strips of edging."""
    for other in near(Edging, edging, meters(5)):
        if edging.precedes(other):
            gap = nearest_gap(edging, other).min()
            emit(other, Measured(gap.value).at(gap.at))
    return Measured.nothing()


A = draw(Edging, "A", [(0, 0), (10, 0)])
B = draw(Edging, "B", [(0, 1), (10, 4)])
C = draw(Edging, "C")
EXAMPLES = [
    Example("Parallel", [A, draw(Edging, "B", [(0, 3), (10, 3)])]),
    Example("Just enough", [A, draw(Edging, "B", [(0, 2), (10, 2)])]),
    Example("One millimetre short", [A, draw(Edging, "B", [(0, 1.999), (10, 3)])], fails("A@B", mm(1999), at=(0, 0))),
    Example("Close at the start", [A, B], fails("A@B", mm(1000), at=(0, 0))),
    Example("Nothing located nearby", [A, C], no_verdict("A", "missing_value"), no_verdict("C", "missing_value")),
    Example(
        "Another could be closer",
        [A, B, C],
        fails("A@B", mm(1000), at=(0, 0)),
        no_verdict("B", "missing_value"),
        no_verdict("C", "missing_value"),
    ),
    Example(
        "Null is also unlocated",
        [A, B, draw(Edging, "C", geometry=None)],
        fails("A@B", mm(1000), at=(0, 0)),
        no_verdict("B", "missing_value"),
        no_verdict("C", "missing_value"),
    ),
]
