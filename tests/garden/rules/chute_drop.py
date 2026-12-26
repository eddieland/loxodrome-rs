from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from tests.garden.kinds import Chute


@rule("chute.drop", version=1, limit=AtMost("max_drop_um"))
def chute_drop(chute: Chute) -> Measured:
    """The fall from the top of the slide stays small."""
    line = chute.geometry
    return Measured(line.start().height_um() - line.end().height_um()).at(line.end())


EXAMPLES = [
    Example("At the limit", [draw(Chute, "C", geometry=[[0, 0, 800], [2, 0, 0]])]),
    Example("One mm higher", [draw(Chute, "C", geometry=[[0, 0, 801], [2, 0, 0]])], fails("C", 801000, at=(2, 0))),
]
