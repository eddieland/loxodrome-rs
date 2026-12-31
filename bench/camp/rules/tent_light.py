from loxodrome.rules import AtLeast, Example, Measured, draw, fails, meters, near, rule

from bench.camp.kinds import Lamp, Tent


@rule(
    "tent.light",
    version=1,
    severity="info",
    reach=meters(15),
    limit=AtLeast("min_lamps", value=1, why="One finds the way back at night."),
)
def tent_light(tent: Tent) -> Measured:
    """There is a lamp somewhere near each tent."""
    lamps = 0
    for lamp in near(Lamp, tent.place(), meters(15)):
        if lamp.place().distance_to(tent.place()) <= meters(12):
            lamps += 1
    return Measured(lamps)


EXAMPLES = [
    Example("Lit", [draw(Tent, "T", [(0, 0)]), draw(Lamp, "L", [(10, 0)])]),
    Example("Dark", [draw(Tent, "T", [(0, 0)]), draw(Lamp, "L", [(14, 0)])], fails("T", 0, at=(0, 0))),
]
