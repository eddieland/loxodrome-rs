from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from tests.park.kinds import Chute, own_crossings


@rule("chute.turns", version=1, limit=AtMost("max_crossings"))
def chute_turns(chute: Chute) -> Measured:
    """Count where a chute meets itself and mark the first place."""
    places = own_crossings(chute)
    if len(places) == 0:
        return Measured(0)
    return Measured(len(places)).at(places[0])


EXAMPLES = [
    Example("Straight back", [draw(Chute, "C", [(1, 0), (1, 10), (1, 8)])], fails("C", 1, at=(1, 10))),
    Example("A narrow hairpin", [draw(Chute, "C", [(1, 0), (1, 10), (1.001, 8)])]),
]
