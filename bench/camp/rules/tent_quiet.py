from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule

from bench.camp.kinds import Tent


@rule(
    "tent.quiet",
    version=1,
    severity="info",
    reach=meters(10),
    limit=AtMost("max_sleepers", value=12, why="Somebody always snores."),
)
def tent_quiet(tent: Tent) -> Measured:
    """How many people sleep around a tent, once there are three tents."""
    if len(near(Tent, tent.place(), meters(10))) < 3:
        return Measured.nothing()
    people = 0
    for other in near(Tent, tent.place(), meters(10)):
        sleeps = other.sleeps
        if sleeps is not None:
            people += sleeps
    return Measured(people)


EXAMPLES = [
    Example("Two may be loud", [draw(Tent, "A", [(0, 0)], sleeps=9), draw(Tent, "B", [(1, 0)], sleeps=9)]),
    Example(
        "Three may not",
        [draw(Tent, id, [(at, 0)], sleeps=5) for at, id in enumerate("ABC")],
        *[fails(id, 15, at=(at, 0)) for at, id in enumerate("ABC")],
    ),
]
