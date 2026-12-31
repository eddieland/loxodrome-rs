from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from bench.camp.kinds import Tap


@rule(
    "tap.tested",
    version=1,
    severity="error",
    limit=AtMost("max_days", value=30, why="The law asks for a test each month."),
)
def tap_tested(tap: Tap) -> Measured:
    """Somebody tested the water lately."""
    days = tap.tested
    if days is None:
        return Measured.nothing()
    return Measured(days)


EXAMPLES = [
    Example("Fresh", [draw(Tap, "W", [(0, 0)], tested=3)]),
    Example("Old", [draw(Tap, "W", [(0, 0)], tested=31)], fails("W", 31, at=(0, 0))),
]
