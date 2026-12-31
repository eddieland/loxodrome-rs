from loxodrome.rules import AtLeast, Example, Length, Measured, draw, emit, fails, meters, mm, near, rule

from bench.camp.kinds import Tent


@rule(
    "tent.room",
    version=1,
    severity="warning",
    reach=meters(4),
    horizon=meters(4),
    limit=AtLeast("min_room_mm", Length, value=2000, why="Guy ropes on both sides."),
)
def tent_room(tent: Tent) -> Measured:
    """Two tents leave room for their ropes. A close pair is reported once."""
    for other in near(Tent, tent, meters(4)):
        if tent.precedes(other):
            emit(other, Measured(tent.distance_to(other)).show(other=other.place()))
    return Measured.nothing()


EXAMPLES = [
    Example("Apart", [draw(Tent, "A", [(0, 0)]), draw(Tent, "B", [(3, 0)])]),
    Example(
        "Too close",
        [draw(Tent, "A", [(0, 0)]), draw(Tent, "B", [(1, 0)])],
        fails("A@B", mm(1000), at=(0, 0), other=(1, 0)),
    ),
]
