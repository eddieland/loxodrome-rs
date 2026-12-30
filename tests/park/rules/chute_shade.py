from loxodrome.rules import AtMost, Drawn, Example, Measured, draw, fails, rule

from tests.park.kinds import Angle, Chute, angle_between, direction_deg, line_direction_deg


@rule("chute.shade", version=1, limit=AtMost("max_turn_deg", Angle))
def chute_shade(chute: Chute) -> Measured:
    """A chute does not head south, as a whole or at its end. Measured from north, to either side."""
    whole = direction_deg(chute.start(), chute.end())
    if whole is None:
        return Measured.nothing()
    at_end = line_direction_deg(chute, chute.end())
    turn = max(angle_between(0.0, whole), angle_between(0.0, at_end))
    # Keep this rule's original rounding to whole millidegrees.
    return Measured(turn.rounded("mdeg")).at(chute.end())


def chute(*at: tuple[float, float]) -> Drawn:
    """Nobody has to know where it leads."""
    return draw(Chute, "C", list(at))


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
