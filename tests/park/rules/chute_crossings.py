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


@rule("chute.crossings", version=1, limit=AtLeast("min_clearance_mm", Length), reach=meters(1))
def chute_crossings(chute: Chute) -> Measured:
    """Check the clearance at every crossing of a water chute."""
    if chute.is_wet:
        for other in near(Chute, chute, meters(1)):
            for at in crossings(chute, other):
                _crossing(chute, other, at)
    return Measured.nothing()


def _crossing(chute: Chute, other: Chute, at: Place) -> None:
    emit(
        other,
        lambda: Measured(abs(chute.geometry.height_at(at) - other.geometry.height_at(other.nearest(at)))).at(at),
        at,
    )


RIDE = draw(Chute, "C", geometry=[(x, 0, mm(2000)) for x in range(5)], is_wet=True)
EXAMPLES = [
    Example(
        "Only the first partner lacks a survey",
        [
            RIDE,
            draw(Chute, "A", [(1, -1), (1, 0), (1, 1)], is_wet=False),
            draw(Chute, "B", geometry=[(2, y, mm(501)) for y in (-1, 0, 1)], is_wet=False),
            draw(Chute, "D", geometry=[(3, y, mm(500)) for y in (-1, 0, 1)], is_wet=False),
        ],
        no_verdict("C@A#1", "missing_height"),
        fails("C@B#2", mm(1499), at=(2, 0)),
    ),
    Example(
        "The same chute crosses twice",
        [
            RIDE,
            draw(
                Chute,
                "B",
                geometry=[(x, y, mm(501)) for x, y in [(1, -1), (1, 0), (1, 1), (3, 1), (3, 0), (3, -1)]],
                is_wet=False,
            ),
        ],
        fails("C@B#1", mm(1499), at=(1, 0)),
        fails("C@B#3", mm(1499), at=(3, 0)),
    ),
    Example("Unknown use", [draw(Chute, "C", [(0, 0), (2, 0)])], no_verdict("C", "missing_value")),
]
