from loxodrome.rules import AtMost, Drawn, Example, Measured, draw, fails, reachable, rule

from tests.park.kinds import Kerb, Walk


@rule("walk.sideways", version=1, limit=AtMost("max_others"))
def walk_sideways(walk: Walk) -> Measured:
    """Count the walks reachable sideways from this one, through any number of neighbours."""
    others = reachable(walk, lambda w: w.beside + w.left.right_of + w.right.left_of)
    return Measured(len(others))


def route(*beside: str) -> list[Drawn]:
    """Join B and C across K and choose the direct links from A."""
    return [
        draw(Walk, "A", [(0, 0), (1, 0)], beside=list(beside), left="L", right="R", kerb=["L", "R"]),
        draw(Walk, "B", [(0, 1), (1, 1)], beside=[], left="K", right="R", kerb=["K", "R"]),
        draw(Walk, "C", [(0, 2), (1, 2)], beside=[], left="L", right="K", kerb=["L", "K"]),
        draw(Walk, "D", [(0, 3), (1, 3)], beside=[], left="L", right="R", kerb=["L", "R"]),
        draw(Kerb, "K", [(0, 1.5), (1, 1.5)]),
        draw(Kerb, "L", [(0, 4), (1, 4)]),
        draw(Kerb, "R", [(0, -1), (1, -1)]),
    ]


EXAMPLES = [
    Example("Self and repeats, then across K", route("A", "B", "B")),
    Example("Connected through B", route("D", "B"), fails("A", 3, at=(0, 0))),
    Example("Across K the other way", route("D", "C"), fails("A", 3, at=(0, 0))),
]
