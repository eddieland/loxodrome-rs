from loxodrome.rules import (
    AtLeast,
    Example,
    Length,
    Measured,
    Place,
    draw,
    emit,
    fails,
    meters,
    mm,
    near,
    no_verdict,
    rule,
)

from tests.park.kinds import Chute, crossings


@rule("chute.clearance", version=1, limit=AtLeast("min_clearance_mm", Length), reach=meters(1))
def chute_clearance(chute: Chute) -> Measured:
    """Check the first crossing with each other chute on a water ride."""
    if chute.is_wet:
        for other in near(Chute, chute, meters(1)):
            for at in crossings(chute, other):
                _crossing(chute, other, at)
                break
    return Measured.nothing()


def _crossing(chute: Chute, other: Chute, at: Place) -> None:
    emit(
        other, lambda: Measured(abs(chute.geometry.height_at(at) - other.geometry.height_at(other.nearest(at)))).at(at)
    )


RIDE = draw(Chute, "C", geometry=[(0, 0, mm(2000)), (4, 0, mm(2000))], is_wet=True)
EXAMPLES = [
    Example(
        "Only the first partner lacks a survey",
        [
            RIDE,
            draw(Chute, "A", [(1, -1), (1, 1)], is_wet=False),
            draw(Chute, "B", geometry=[(2, -1, mm(501)), (2, 1, mm(501))], is_wet=False),
            draw(Chute, "D", geometry=[(3, -1, mm(500)), (3, 1, mm(500))], is_wet=False),
        ],
        no_verdict("C@A", "missing_height"),
        fails("C@B", mm(1499), at=(2, 0)),
    ),
    Example("Unknown use", [draw(Chute, "C", [(0, 0), (2, 0)])], no_verdict("C", "missing_value")),
]
