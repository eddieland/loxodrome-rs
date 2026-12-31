from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from bench.camp.kinds import Plot, Tent


@rule(
    "tent.plot",
    version=1,
    severity="warning",
    limit=AtMost("max_outside", value=0, why="The neighbour paid for that ground."),
)
def tent_plot(tent: Tent) -> Measured:
    """A tent stands on its own plot."""
    return Measured(0 if tent.plot.holds(tent.place()) else 1)


PLOT = draw(Plot, "P", [(0, 0), (9, 0), (9, 9), (0, 9)])
EXAMPLES = [
    Example("At home", [PLOT, draw(Tent, "T", [(4, 4)], plot="P")]),
    Example("Next door", [PLOT, draw(Tent, "T", [(12, 4)], plot="P")], fails("T", 1, at=(12, 4))),
]
