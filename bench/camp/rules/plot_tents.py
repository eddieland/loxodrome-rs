from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from bench.camp.kinds import Plot, Tent


@rule(
    "plot.tents",
    version=1,
    severity="warning",
    limit=AtMost("max_too_many", value=0, why="That is what the contract says."),
)
def plot_tents(plot: Plot) -> Measured:
    """No more tents than the plot may have."""
    return Measured(max(len(plot.tents) - plot.most, 0))


PLOT = draw(Plot, "P", [(0, 0), (9, 0), (9, 9), (0, 9)], most=1)
EXAMPLES = [
    Example("One", [PLOT, draw(Tent, "A", [(4, 4)], plot="P")]),
    Example(
        "Two",
        [PLOT, draw(Tent, "A", [(4, 4)], plot="P"), draw(Tent, "B", [(6, 4)], plot="P")],
        fails("P", 1, at=(0, 0)),
    ),
]
