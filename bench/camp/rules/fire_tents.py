from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, near, rule

from bench.camp.kinds import Fire, Tent


@rule(
    "fire.tents",
    version=1,
    severity="info",
    reach=meters(10),
    limit=AtMost("max_tents", value=4, why="More people than that need a second fire."),
)
def fire_tents(fire: Fire) -> Measured:
    """One fire is for a few tents."""
    return Measured(len(near(Tent, fire, meters(10))))


FIRE = draw(Fire, "F", [(0, 0)])
EXAMPLES = [
    Example("Four", [FIRE, *[draw(Tent, f"T{at}", [(6, at)]) for at in range(4)]]),
    Example("Five", [FIRE, *[draw(Tent, f"T{at}", [(6, at)]) for at in range(5)]], fails("F", 5, at=(0, 0))),
]
