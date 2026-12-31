from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, mm, near, rule

from bench.camp.kinds import Tap, Tent

FAR = meters(40)


@rule(
    "tent.water",
    version=3,
    severity="warning",
    reach=FAR,
    horizon=FAR,
    limit=AtMost("max_way_mm", Length, value=30_000, why="Children carry the water."),
)
def tent_water(tent: Tent) -> Measured:
    """The nearest tap is a short walk away."""
    way = FAR
    for tap in near(Tap, tent, FAR):
        way = tent.distance_to(tap)
        break
    return Measured(way)


EXAMPLES = [
    Example("Short", [draw(Tent, "T", [(0, 0)]), draw(Tap, "W", [(20, 0)])]),
    Example("Long", [draw(Tent, "T", [(0, 0)]), draw(Tap, "W", [(35, 0)])], fails("T", mm(35_000), at=(0, 0))),
]
