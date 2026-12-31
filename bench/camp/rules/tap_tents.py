from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule

from bench.camp.kinds import Tap, Tent


@rule(
    "tap.tents",
    version=1,
    severity="info",
    reach=meters(25),
    limit=AtMost("max_tents", value=20, why="There is a queue in the morning."),
)
def tap_tents(tap: Tap) -> Measured:
    """A tap serves some tents, and no crowd."""
    return Measured(len(near(Tent, tap.place(), meters(25))))


TAP = draw(Tap, "W", [(0, 0)])
EXAMPLES = [
    Example("Enough", [TAP, *[draw(Tent, f"T{at}", [(at, 5)]) for at in range(20)]]),
    Example("A queue", [TAP, *[draw(Tent, f"T{at}", [(at, 5)]) for at in range(21)]], fails("W", 21, at=(0, 0))),
]
