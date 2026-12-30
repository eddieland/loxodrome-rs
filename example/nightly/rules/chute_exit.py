from loxodrome.rules import AtMost, Drawn, Example, Length, Measured, draw, fails, mm, no_verdict, rule

from example.nightly.kinds import Chute, Pit


@rule(
    "chute.exit",
    version=1,
    limit=AtMost("max_offset_mm", Length, value=500, why="Try keeping the exit near the centre of the landing."),
    severity="warning",
    trial=True,
)
def chute_exit(chute: Chute) -> Measured:
    """How far from the centre of the landing is the exit?"""
    end = chute.end()
    return Measured(end.distance_to(chute.into.place())).at(end)


def _ride(x: float) -> list[Drawn]:
    return [draw(Pit, "P", [(x, 0)]), draw(Chute, "C", [(2, 0), (0, 0)], into="P")]


EXAMPLES = [
    Example("At the edge", _ride(0.5)),
    Example("Too far", _ride(0.501), fails("C", mm(501), at=(0, 0))),
    Example("No landing given", [draw(Chute, "C", [(2, 0), (0, 0)])], no_verdict("C", "missing_link")),
]
