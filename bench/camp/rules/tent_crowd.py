from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule

from bench.camp.kinds import Tent


@rule(
    "tent.crowd",
    version=1,
    severity="warning",
    reach=meters(10),
    limit=AtMost("max_tents", value=6, why="A fire engine still finds a way."),
)
def tent_crowd(tent: Tent) -> Measured:
    """Not too many tents in one place."""
    return Measured(len(near(Tent, tent.place(), meters(10))) - 1)


EXAMPLES = [
    Example("Alone", [draw(Tent, "T", [(0, 0)])]),
    Example(
        "Seven neighbours",
        [draw(Tent, f"T{i}", [(i * 1.2, 0)]) for i in range(8)],
        *[fails(f"T{i}", 7, at=(i * 1.2, 0)) for i in range(8)],
    ),
]
