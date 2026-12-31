from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, mm, near, rule

from bench.camp.kinds import Tent, Tree


@rule(
    "tent.branches",
    version=1,
    severity="warning",
    reach=meters(8),
    limit=AtMost("max_trees_that_reach", value=0, why="Old trees come down whole."),
)
def tent_branches(tent: Tent) -> Measured:
    """No tree may fall on a tent if a third of it breaks off."""
    reach = 0
    for tree in near(Tree, tent.place(), meters(8)):
        height = tree.height
        if height is not None and tree.place().distance_to(tent.place()) * 3 < height:
            reach += 1
    return Measured(reach)


TENT = draw(Tent, "T", [(0, 0)])
EXAMPLES = [
    Example("Small tree", [TENT, draw(Tree, "A", [(4, 0)], height=mm(9000))]),
    Example("Tall tree", [TENT, draw(Tree, "A", [(4, 0)], height=mm(15_000))], fails("T", 1, at=(0, 0))),
]
