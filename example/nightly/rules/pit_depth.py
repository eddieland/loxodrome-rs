from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, mm, no_verdict, rule

from example.nightly.kinds import Pit


@rule(
    "pit.depth",
    version=1,
    limit=AtLeast("min_depth_mm", Length, value=300, why="Ask for the inspection record below this depth of sand."),
    severity="warning",
)
def pit_depth(pit: Pit) -> Measured:
    """Check the sand at the landing."""
    depth = pit.depth
    if depth is None:
        return Measured.nothing()
    return Measured(depth)


EXAMPLES = [
    Example("Enough", [draw(Pit, "P", [(0, 0)], depth=mm(300))]),
    Example("Shallow", [draw(Pit, "P", [(0, 0)], depth=mm(299))], fails("P", mm(299), at=(0, 0))),
    Example("Mat", [draw(Pit, "P", [(0, 0)], depth=None)]),
    Example("Unmeasured", [draw(Pit, "P", [(0, 0)])], no_verdict("P", "missing_value")),
]
