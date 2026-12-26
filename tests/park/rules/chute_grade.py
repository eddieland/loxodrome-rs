from loxodrome.rules import AtMost, Example, Measured, NoVerdict, draw, fails, mm, no_verdict, rule

from tests.park.kinds import Chute


@rule("chute.grade", version=1, limit=AtMost("max_fall_mm_for_each_m"))
def chute_grade(chute: Chute) -> Measured:
    """Check the average fall of a chute. A wet surface needs a separate survey."""
    if chute.is_wet:
        raise NoVerdict("cannot_measure", chute)
    fall = chute.start().height() - chute.end().height()
    return Measured(round(fall.count("mm") / chute.length().count("m")))


EXAMPLES = [
    Example(
        "A vertical drop and a wet chute do not hide a steep one",
        [
            draw(Chute, "A", [(0, 0), (0, 0)], is_wet=False, heights=[mm(500), mm(0)]),
            draw(Chute, "B", [(0, 0), (1, 0)], is_wet=True),
            draw(Chute, "C", [(0, 0), (1, 0)], is_wet=False, heights=[mm(501), mm(0)]),
        ],
        no_verdict("A", "arithmetic"),
        no_verdict("B", "cannot_measure"),
        fails("C", 501, at=(0, 0)),
    ),
    Example("At the limit", [draw(Chute, "D", [(0, 0), (1, 0)], is_wet=False, heights=[mm(500), mm(0)])]),
    Example("No survey", [draw(Chute, "E", [(0, 0), (1, 0)])], no_verdict("E", "missing_value")),
]
