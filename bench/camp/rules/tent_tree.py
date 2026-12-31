from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, near, rule

from bench.camp.kinds import Tent, Tree


@rule(
    "tent.tree",
    version=1,
    severity="warning",
    reach=meters(3),
    horizon=meters(3),
    limit=AtLeast("min_room_mm", Length, value=1500, why="Branches fall straight down."),
)
def tent_tree(tent: Tent) -> Measured:
    """A tent stands clear of the nearest trunk."""
    for tree in near(Tree, tent, meters(3)):
        return Measured(tent.distance_to(tree)).show(trunk=tree.place())
    return Measured.nothing()


EXAMPLES = [
    Example("Clear", [draw(Tent, "T", [(0, 0)]), draw(Tree, "A", [(2, 0)])]),
    Example(
        "Under it",
        [draw(Tent, "T", [(0, 0)]), draw(Tree, "A", [(1, 0)])],
        fails("T", mm(1000), at=(0, 0), trunk=(1, 0)),
    ),
]
