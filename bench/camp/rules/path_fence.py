from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule

from bench.camp.kinds import Fence, Path, crossings


@rule(
    "path.fence",
    version=1,
    severity="warning",
    reach=meters(1),
    limit=AtMost("max_crossings", value=0, why="There is no gate."),
)
def path_fence(path: Path) -> Measured:
    """No path runs into a fence."""
    count = 0
    for fence in near(Fence, path, meters(1)):
        count += len(crossings(path, fence))
    return Measured(count)


PATH = draw(Path, "P", [(0, 0), (20, 0)])
EXAMPLES = [
    Example("Beside", [PATH, draw(Fence, "F", [(0, 0.5), (20, 0.5)])]),
    Example("Across", [PATH, draw(Fence, "F", [(10, -5), (10, 5)])], fails("P", 1, at=(0, 0))),
]
