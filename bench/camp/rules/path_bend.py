from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from bench.camp.kinds import Angle, Path, turns


@rule(
    "path.bend",
    version=1,
    severity="info",
    limit=AtMost("max_turn_deg", Angle, value=100, why="The cart does not get around."),
)
def path_bend(path: Path) -> Measured:
    """No bend is too sharp."""
    at = path.start()
    sharpest = Angle(0, "deg")
    for corner, turn in turns(path):
        if abs(turn) > sharpest:
            sharpest, at = abs(turn), corner
    return Measured(sharpest).at(at)


EXAMPLES = [
    Example("Square", [draw(Path, "P", [(0, 0), (9, 0), (9, 9)])]),
    Example("Back again", [draw(Path, "P", [(0, 0), (9, 0), (0, 9)])], fails("P", Angle(135, "deg"), at=(9, 0))),
]
