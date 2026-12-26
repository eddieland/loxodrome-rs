from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from tests.survey.kinds import Chute


@rule("chute.drop", version=1, limit=AtMost("max_drop_um"))
def chute_drop(chute: Chute) -> Measured:
    """Limit the vertical drop from the slide platform to the exit."""
    descent = chute.descent
    return Measured(descent.start().height_um() - descent.end().height_um()).at(descent.end())


EXAMPLES = [
    Example(
        "A drop of exactly 1250 mm is allowed",
        [draw(Chute, "A", descent=[[0, 0, 1320], [3, 1, 70]])],
    ),
    Example(
        "A drop of 1251 mm exceeds the limit",
        [draw(Chute, "B", descent=[[0, 0, 1321], [3, 1, 70]])],
        fails("B", 1251000, at=(3, 1)),
    ),
]
