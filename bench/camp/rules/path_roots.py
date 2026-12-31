from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, near, rule

from bench.camp.kinds import Path, Tree


@rule(
    "path.roots",
    version=1,
    severity="info",
    reach=meters(1.5),
    horizon=meters(1.5),
    limit=AtLeast("min_room_mm", Length, value=1000, why="Roots lift the paving."),
)
def path_roots(path: Path) -> Measured:
    """Trees stand back from each drawn position of a path."""
    for place in path.places():
        for tree in near(Tree, place, meters(1.5)):
            return Measured(place.distance_to(tree)).at(place)
    return Measured.nothing()


PATH = draw(Path, "P", [(0, 0), (20, 0)])
EXAMPLES = [
    Example("Back", [PATH, draw(Tree, "A", [(20, 1.2)])]),
    Example("On it", [PATH, draw(Tree, "A", [(20, 0.5)])], fails("P", mm(500), at=(20, 0))),
]
