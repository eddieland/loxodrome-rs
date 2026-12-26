from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from loxodrome.rules.rule import Drawn

from tests.garden.kinds import Door


@rule("door.height", version=1, limit=AtMost("max_height_um"))
def door_height(door: Door) -> Measured:
    """The handle is within reach above the sill."""
    handle = door.handle.place()
    return Measured(handle.height_um() - door.sill_um).at(handle)


def _door(z: int) -> Drawn:
    outline = {"shell": [[0, 0], [2, 0], [2, 1]], "holes": []}
    return draw(Door, "D", outline=outline, handle=[1, 0, z], sill_um=100)


EXAMPLES = [
    Example("At the limit", [_door(900100)]),
    Example("One micrometer higher", [_door(900101)], fails("D", 900001, at=(1, 0))),
]
