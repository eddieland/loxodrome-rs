from loxodrome.rules import AreaSize, AtLeast, Drawn, Example, Result, check, dm2, draw, fails, limit, rule

from tests.park.kinds import Pit


@rule("pit.size", version=2, severity="warning")
def pit_size(
    pit: Pit,
    min_size_dm2: AtLeast[AreaSize] = limit(
        400 * dm2, round_to=dm2(1), why="One child lands while another one gets up"
    ),
) -> Result:
    """A pit has room, seen from above."""
    return check(pit.geometry.size() >= min_size_dm2)


def _pit(north: float) -> Drawn:
    """2 m wide."""
    return draw(Pit, "P", [(0, 0), (2, 0), (2, north), (0, north)])


EXAMPLES = [
    Example("4 square meters", [_pit(2)]),
    Example("Two square decimeters less", [_pit(1.99)], fails("P", dm2(398), at=(0, 0))),
    Example("Half of a square", [draw(Pit, "P", [(0, 0), (2, 0), (0, 2)])], fails("P", dm2(200), at=(0, 0))),
]
