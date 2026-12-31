from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, mm, rule

from bench.camp.kinds import Path


@rule(
    "path.width",
    version=1,
    severity="warning",
    limit=AtLeast("min_width_mm", Length, value=1200, why="A wheelchair passes."),
)
def path_width(path: Path) -> Measured:
    """A path is wide enough."""
    return Measured(path.width)


EXAMPLES = [
    Example("Wide", [draw(Path, "P", [(0, 0), (9, 0)], width=mm(1500))]),
    Example("Narrow", [draw(Path, "P", [(0, 0), (9, 0)], width=mm(900))], fails("P", mm(900), at=(0, 0))),
]
