from loxodrome.rules import AtLeast, Example, Measured, draw, fails, rule

from bench.camp.kinds import Plot


@rule(
    "plot.size",
    version=1,
    severity="info",
    limit=AtLeast("min_size_m2", value=40, why="A tent, a table and a car."),
)
def plot_size(plot: Plot) -> Measured:
    """A plot is worth its price."""
    return Measured(round(plot.geometry.square_meters()))


EXAMPLES = [
    Example("Enough", [draw(Plot, "P", [(0, 0), (9, 0), (9, 9), (0, 9)])]),
    Example("Tiny", [draw(Plot, "P", [(0, 0), (5, 0), (5, 5), (0, 5)])], fails("P", 25, at=(0, 0))),
]
