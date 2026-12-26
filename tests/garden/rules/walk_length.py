from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, mm, rule
from loxodrome.rules.rule import Drawn

from tests.garden.kinds import Walk


@rule("walk.length", version=1, limit=AtLeast("min_length_mm", Length))
def walk_length(walk: Walk) -> Measured:
    """A walk has enough gravel path."""
    return Measured(walk.geometry.length())


def _walk(end: float) -> Drawn:
    return draw(Walk, "W", geometry=[[[0, 0], [1, 0]], [[5, 0], [end, 0]]])


EXAMPLES = [
    Example("Two stretches make three meters", [_walk(7)]),
    Example("A millimeter short", [_walk(6.999)], fails("W", mm(2999), at=(0, 0))),
    Example("Leave out the four meter break", [_walk(6)], fails("W", mm(2000), at=(0, 0))),
]
