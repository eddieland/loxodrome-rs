from loxodrome.rules import AtMost, Drawn, Example, Length, Measured, draw, fails, mm, no_verdict, paired_gap, rule

from bench.width.kinds import Bank, Walk


@rule("walk.odd_width", version=1, limit=AtMost("max_difference_mm", Length))
def odd_width(walk: Walk) -> Measured:
    """A walk is about as wide as the walks beside it."""
    worst = mm(0)
    width = paired_gap(walk.left, walk.right).mean()
    for other in walk.beside:
        difference = abs(width - paired_gap(other.left, other.right).mean())
        worst = max(worst, difference)
    return Measured(worst).at(walk.left[0].start())


def _pair(width: float) -> list[Drawn]:
    return [
        draw(Bank, "L", [(0, 0), (4, 0)]),
        draw(Bank, "M", [(0, 1), (4, 1)]),
        draw(Bank, "R", [(0, 1 + width), (4, 1 + width)]),
        draw(Walk, "A", left=["L"], right=["M"], beside=["B"]),
        draw(Walk, "B", left=["M"], right=["R"], beside=["A"]),
    ]


EXAMPLES = [
    Example("Just inside", _pair(1.4995)),
    Example(
        "Just outside",
        _pair(1.5005),
        fails("A", mm(500.5), at=(0, 0)).within(mm(0.35)),
        fails("B", mm(500.5), at=(0, 1)).within(mm(0.35)),
    ),
    Example("Missing edge", _pair(1)[:2] + _pair(1)[3:], no_verdict("A", "schema"), no_verdict("B", "schema")),
]
