from loxodrome.rules import AtMost, Drawn, Example, Measured, draw, fails, meters, mm, near, rule

from bench.camp.kinds import Tent, Tree


@rule(
    "tent.shade",
    version=1,
    severity="info",
    reach=meters(8),
    limit=AtMost("max_tall_trees", value=3, why="It never dries under more."),
)
def tent_shade(tent: Tent) -> Measured:
    """Count the tall trees around a tent."""
    tall = 0
    for tree in near(Tree, tent.place(), meters(8)):
        height = tree.height
        if height is not None and height > meters(10):
            tall += 1
    return Measured(tall)


def _trees(count: int) -> list[Drawn]:
    return [draw(Tree, f"A{at}", [(1 + at, 0)], height=mm(12_000)) for at in range(count)]


EXAMPLES = [
    Example("Some shade", [draw(Tent, "T", [(0, 0)]), *_trees(3)]),
    Example("Too much", [draw(Tent, "T", [(0, 0)]), *_trees(4)], fails("T", 4, at=(0, 0))),
]
