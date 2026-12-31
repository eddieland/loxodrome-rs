from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule

from bench.camp.kinds import Lamp, Path


@rule(
    "path.lit",
    version=1,
    severity="warning",
    reach=meters(15),
    limit=AtMost("max_dark_corners", value=0, why="People come home late."),
)
def path_lit(path: Path) -> Measured:
    """There is light at each drawn position of a path."""
    dark = 0
    for place in path.places():
        if len(near(Lamp, place, meters(15))) == 0:
            dark += 1
    return Measured(dark)


PATH = draw(Path, "P", [(0, 0), (20, 0)])
EXAMPLES = [
    Example("Both ends", [PATH, draw(Lamp, "L", [(10, 0)])]),
    Example("One end", [PATH, draw(Lamp, "L", [(0, 0)])], fails("P", 1, at=(0, 0))),
]
