from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, mm, no_verdict, rule
from loxodrome.rules.rule import Drawn

from tests.park.kinds import Chute, Pit, drops, sand, steepest


@rule("chute.drops", version=1, limit=AtMost("max_drop_mm", Length))
def chute_drops(chute: Chute) -> Measured:
    """No part of a chute drops far, less what the sand at its end softens."""
    place = steepest(chute)
    if place is None:
        return Measured.nothing()
    most = max(drops(chute))
    soft = sand(chute)
    return Measured(most if soft is None else most - soft).at(place)


def chute(*heights: float) -> Drawn:
    """From the west into the pit."""
    return draw(Chute, "C", at=[(0, 0), (2, 0), (4, 0)], into="P", heights=[meters(one) for one in heights])


def pit(depth: Length | None) -> Drawn:
    """At the end of the chute."""
    return draw(Pit, "P", at=[(4, -1), (6, -1), (6, 1), (4, 1)], depth=depth)


EXAMPLES = [
    Example("In two halves", [chute(3, 1.5, 0), pit(None)]),
    Example("All at once at its end", [chute(2, 1.9, 0), pit(None)], fails("C", mm(1900), at=(2, 0))),
    Example("Into deep sand", [chute(2, 1.9, 0), pit(mm(400))]),
    Example("Into some sand", [chute(2, 0.2, 0), pit(mm(200))], fails("C", mm(1600), at=(0, 0))),
    Example("It is flat", [chute(1, 1, 1)]),
    Example(
        "Nobody knows how deep the sand is",
        [chute(2, 1, 0), draw(Pit, "P", at=[(4, -1), (6, -1), (6, 1), (4, 1)])],
        no_verdict("C", "missing_value"),
    ),
    Example(
        "Nobody measured how high it is",
        [draw(Chute, "C", at=[(0, 0), (2, 0)], into="P"), pit(None)],
        no_verdict("C", "missing_height"),
    ),
]
