from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from loxodrome.rules.rule import Drawn

from tests.park.kinds import Angle, Chute, direction_deg, line_direction_deg, turn_deg


@rule("chute.shade", version=1, limit=AtMost("max_turn_deg", Angle))
def chute_shade(chute: Chute) -> Measured:
    """A chute does not head south, as a whole or at its end. Measured from north, to either side."""
    whole = direction_deg(chute.start(), chute.end())
    if whole is None:
        return Measured.nothing()
    at_end = line_direction_deg(chute, chute.end())
    turn = max(abs(turn_deg(0.0, whole)), abs(turn_deg(0.0, at_end)))
    return Measured(Angle(turn, "deg")).at(chute.end())


def chute(*at: tuple[float, float]) -> Drawn:
    """Nobody has to know where it leads."""
    return draw(Chute, "C", at=list(at))


EXAMPLES = [
    Example("To the north", [chute((0, 0), (0, 5))], north_up=True),
    Example("To the west", [chute((0, 0), (-5, 0))], north_up=True),
    Example("To the south", [chute((0, 0), (0, -5))], fails("C", Angle(180, "deg"), at=(0, -5)), north_up=True),
    Example(
        "To the south and west",
        [chute((0, 0), (-5, -5))],
        fails("C", Angle(135, "deg"), at=(-5, -5)),
        north_up=True,
    ),
    Example(
        "Only its end turns south",
        [chute((0, 0), (0, 9), (3, 9), (3, 6))],
        fails("C", Angle(180, "deg"), at=(3, 6)),
        north_up=True,
    ),
    Example("It ends where it starts", [chute((0, 0), (3, 0), (3, 3), (0, 0))], north_up=True),
]
