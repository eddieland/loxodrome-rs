from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.park.kinds import Kerb, Walk


@rule("walk.pace", version=1, limit=AtMost("max_pace"))
def walk_pace(walk: Walk) -> Measured:
    """Keep the pace down from the first kerb."""
    return Measured(walk.pace).at(walk.kerb[0].start())


edge = draw(Kerb, "K", [(2, 0), (3, 0)])
EXAMPLES = [
    Example("At the limit", [draw(Walk, "W", [(0, 0), (1, 0)], pace=100, kerb=["K"]), edge]),
    Example("Too fast", [draw(Walk, "W", [(0, 0), (1, 0)], pace=101, kerb=["K"]), edge], fails("W", 101, at=(2, 0))),
    Example("No kerb", [draw(Walk, "A/B", [(0, 0), (1, 0)], pace=100, kerb=[])], no_verdict("A%2FB", "schema")),
    Example("No list", [draw(Walk, "W", [(0, 0), (1, 0)], pace=100)], no_verdict("W", "schema")),
    Example("Missing row", [draw(Walk, "W", [(0, 0), (1, 0)], pace=100, kerb=["K"])], no_verdict("W", "schema")),
]
