from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, near, rule

from bench.camp.kinds import Fire, Tree


@rule(
    "fire.trees",
    version=1,
    severity="error",
    reach=meters(6),
    horizon=meters(6),
    limit=AtLeast("min_room_mm", Length, value=3000, why="Roots burn under the ground."),
)
def fire_trees(fire: Fire) -> Measured:
    """No fire burns next to a tree."""
    closest = meters(6)
    for tree in near(Tree, fire, meters(6)):
        closest = min(closest, fire.distance_to(tree))
    return Measured(closest)


EXAMPLES = [
    Example("In the open", [draw(Fire, "F", [(0, 0)]), draw(Tree, "A", [(4, 0)])]),
    Example("On the roots", [draw(Fire, "F", [(0, 0)]), draw(Tree, "A", [(2, 0)])], fails("F", mm(2000), at=(0, 0))),
]
