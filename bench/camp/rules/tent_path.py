from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, near, rule

from bench.camp.kinds import Path, Tent


@rule(
    "tent.path",
    version=1,
    severity="warning",
    reach=meters(5),
    horizon=meters(5),
    limit=AtLeast("min_room_mm", Length, value=1000, why="Nobody trips over a rope in the dark."),
)
def tent_path(tent: Tent) -> Measured:
    """A tent stands back from the nearest path, measured from its side."""
    for path in near(Path, tent, meters(5)):
        return Measured(max(tent.distance_to(path) - path.width / 2, mm(0))).show(path=path.nearest(tent.place()))
    return Measured.nothing()


TENT = draw(Tent, "T", [(0, 0)])
EXAMPLES = [
    Example("Back", [TENT, draw(Path, "P", [(-5, 3), (5, 3)], width=mm(2000))]),
    Example(
        "On the edge",
        [TENT, draw(Path, "P", [(-5, 1.5), (5, 1.5)], width=mm(2000))],
        fails("T", mm(500), at=(0, 0), path=(0, 1.5)),
    ),
]
