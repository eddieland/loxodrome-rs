from loxodrome.rules import AtLeast, Example, Measured, draw, fails, rule
from loxodrome.rules.rule import Drawn

from tests.park.kinds import Pit


@rule(
    "pit.size",
    version=1,
    # 1 square meter is 100 square decimeters. A corner lies on 0.1 mm, so smaller units would count that.
    limit=AtLeast("min_size_dm2"),
)
def pit_size(pit: Pit) -> Measured:
    """A pit has room, seen from above."""
    return Measured(round(pit.geometry.square_meters() * 100))


def _pit(north: float) -> Drawn:
    """2 m wide."""
    return draw(Pit, "P", [(0, 0), (2, 0), (2, north), (0, north)])


EXAMPLES = [
    Example("4 square meters", [_pit(2)]),
    Example("Two square decimeters less", [_pit(1.99)], fails("P", 398, at=(0, 0))),
    Example("Half of a square", [draw(Pit, "P", [(0, 0), (2, 0), (0, 2)])], fails("P", 200, at=(0, 0))),
]
