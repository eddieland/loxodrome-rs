from loxodrome.rules import AtMost, Drawn, Example, Length, Measured, draw, fails, heights, mm, no_verdict, rule

from tests.park.kinds import Chute


@rule("chute.spike", version=1, limit=AtMost("max_deviation_mm", Length))
def chute_spike(chute: Chute) -> Measured:
    """Check the chute survey for a wrong height, either a bump or a hollow."""
    second = heights(chute).change_over(mm(200)).change_over(mm(200))
    bump = second.min()
    hollow = second.max()
    if hollow.value > mm(0) - bump.value:
        return Measured(hollow.value * 0.5).at(hollow.beside)
    return Measured(bump.value * -0.5).at(bump.beside)


def _survey(middle: int) -> list[Drawn]:
    return [
        draw(
            Chute,
            "C",
            geometry=[(0, 0, mm(100)), (0.3, 0, mm(100)), (0.4, 0, mm(middle)), (0.5, 0, mm(100)), (0.8, 0, mm(100))],
        )
    ]


EXAMPLES = [
    Example("Bump", _survey(120), fails("C", mm(20), at=(0.4, 0))),
    Example("Hollow", _survey(80), fails("C", mm(20), at=(0.4, 0))),
    Example("At the limit", _survey(115)),
    Example("Just above", _survey(116), fails("C", mm(16), at=(0.4, 0))),
    Example("Even slope", [draw(Chute, "C", geometry=[(0, 0, mm(160)), (0.8, 0, mm(0))])]),
    Example("Bend", [draw(Chute, "C", geometry=[(0, 0, mm(120)), (0.4, 0, mm(80)), (0.8, 0, mm(0))])]),
    Example(
        "Step",
        [draw(Chute, "C", geometry=[(0, 0, mm(100)), (0.3, 0, mm(100)), (0.4, 0, mm(0)), (0.55, 0, mm(0))])],
        fails("C", mm(50), at=(0.2, 0)),
    ),
    Example("Missing height", [draw(Chute, "C", [(0, 0), (0.8, 0)])], no_verdict("C", "missing_height")),
    Example("Short", [draw(Chute, "C", geometry=[(0, 0, mm(100)), (0.3, 0, mm(100))])], no_verdict("C", "too_short")),
]
