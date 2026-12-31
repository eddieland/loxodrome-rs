from loxodrome.rules import AtLeast, Example, Measured, draw, fails, meters, near, rule

from bench.camp.kinds import Fire, Tap


@rule(
    "fire.water",
    version=1,
    severity="error",
    reach=meters(40),
    limit=AtLeast("min_taps", value=1, why="Somebody has to put it out."),
)
def fire_water(fire: Fire) -> Measured:
    """Water is not far from a fire."""
    return Measured(len(near(Tap, fire, meters(40))))


EXAMPLES = [
    Example("Water", [draw(Fire, "F", [(0, 0)]), draw(Tap, "W", [(30, 0)])]),
    Example("None", [draw(Fire, "F", [(0, 0)]), draw(Tap, "W", [(50, 0)])], fails("F", 0, at=(0, 0))),
]
