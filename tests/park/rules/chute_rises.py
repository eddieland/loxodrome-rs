from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, heights, meters, mm, no_verdict, rule

from tests.park.kinds import Chute


@rule("chute.rises", version=1, limit=AtMost("max_rise_mm", Length))
def chute_rises(chute: Chute) -> Measured:
    """Limit the largest rise of at least 100 mm over at most five meters."""
    most = mm(0)
    answer = Measured.nothing()
    for rise in heights(chute).swings(at_least=mm(100)):
        if rise.change > most and rise.length <= meters(5):
            most = rise.change
            answer = Measured(most).at(rise.start.at).show(to=rise.end.at)
    return answer


EXAMPLES = [
    Example(
        "Leave the low late and reach the high early",
        [draw(Chute, "C", geometry=[(i, 0, mm(z)) for i, z in enumerate([200, 0, 0, 80, 60, 200, 200, 100])])],
        fails("C", mm(200), at=(2, 0), to=(5, 0)),
    ),
    Example("Long climb", [draw(Chute, "C", geometry=[(0, 0, mm(0)), (6, 0, mm(500))])]),
    Example("Missing height", [draw(Chute, "C", [(0, 0), (2, 0)])], no_verdict("C", "missing_height")),
]
