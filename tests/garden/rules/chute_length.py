from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, mm, rule

from tests.garden.kinds import Chute


@rule("chute.length", version=1, limit=AtLeast("min_length_mm", Length))
def chute_length(chute: Chute) -> Measured:
    """A chute has enough run in plan."""
    return Measured(chute.geometry.length())


EXAMPLES = [
    Example("Two meters", [draw(Chute, "C", geometry=[[0, 0, 900], [2, 0, 0]])]),
    Example("Short", [draw(Chute, "C", geometry=[[0, 0, 900], [1.999, 0, 0]])], fails("C", mm(1999), at=(0, 0))),
]
