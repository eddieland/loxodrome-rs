from loxodrome.rules import AtLeast, Example, Length, Result, check, distance, draw, fails, limit, m, mm, pairs, rule

from bench.camp.kinds import Lamp


@rule(
    "lamp.lamp",
    version=1,
    severity="info",
    each=pairs(Lamp, within=m(6)),
)
def lamp_lamp(
    lamp: Lamp,
    other: Lamp,
    min_apart_mm: AtLeast[Length] = limit(mm(4000), round_to=mm(1), why="One of them is wasted."),
) -> Result:
    """Two lamps do not light the same corner."""
    return check(distance(lamp, other) >= min_apart_mm, at=lamp, beside=other)


EXAMPLES = [
    Example("Apart", [draw(Lamp, "A", [(0, 0)]), draw(Lamp, "B", [(5, 0)])]),
    Example(
        "Together",
        [draw(Lamp, "A", [(0, 0)]), draw(Lamp, "B", [(3, 0)])],
        fails("A@B", mm(3000), at=(0, 0), beside=(3, 0)),
    ),
]
