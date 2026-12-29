from loxodrome.rules import AtMost, Drawn, Example, Measured, draw, fails, in_order, no_verdict, rule

from tests.park.kinds import Walk


@rule("walk.first", version=1, limit=AtMost("max_paces"))
def walk_first(walk: Walk) -> Measured:
    """The first walk beside this one, in id order, keeps a slow pace."""
    side = in_order(walk.beside)
    if not side:
        return Measured.nothing()
    return Measured(side[0].pace)


def pair(b: int, c: int) -> list[Drawn]:
    """Write the later id first, independently of pace."""
    return [
        draw(Walk, "A", [(0, 0), (1, 0)], beside=["C", "B"]),
        draw(Walk, "C", [(0, 2), (1, 2)], pace=c, beside=[]),
        draw(Walk, "B", [(0, 1), (1, 1)], pace=b, beside=[]),
    ]


EXAMPLES = [
    Example("B is first by id", pair(3, 9)),
    Example("Swap the paces", pair(9, 3), fails("A", 9, at=(0, 0))),
    Example("At the limit", pair(5, 9)),
    Example("One over", pair(6, 3), fails("A", 6, at=(0, 0))),
    Example("Unknown list", [draw(Walk, "A", [(0, 0), (1, 0)])], no_verdict("A", "missing_link")),
]
