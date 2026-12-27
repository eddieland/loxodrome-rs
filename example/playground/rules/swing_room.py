from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, no_verdict, rule

from example.playground.kinds import Swing
from example.playground.words import draw_swing, room


@rule(
    "swing.room",
    version=1,
    limit=AtLeast("min_room_mm", Length),
)
def swing_room(swing: Swing) -> Measured:
    """Seats of a swing hang far enough apart.

    The rule measures the length of the beam, seen from above, and divides it by the
    number of seats. A swing with zero seats has no comparison.
    """
    if swing.seats == 0:
        return Measured.nothing()
    return Measured(room(swing))


EXAMPLES = [
    Example("Two seats on 2.4 m, which is just enough", [draw_swing("A", mm(2_400), 2)]),
    Example("Two seats on 2.398 m", [draw_swing("A", mm(2_398), 2)], fails("A", mm(1_199), at=(0, 0))),
    Example("One meter for each toddler is enough", [draw_swing("A", meters(2), 2, age_group="toddlers")]),
    Example(
        "Nobody said who it is for", [draw_swing("A", meters(2), 2, age_group=None)], fails("A", meters(1), at=(0, 0))
    ),
    Example(
        "The beam is bent: 3 m and 4 m, for five seats",
        [draw(Swing, "A", [(0, 0), (3, 0), (3, 4)], seats=5, age_group="all")],
    ),
    Example("The seats are gone", [draw_swing("A", meters(1), 0)]),
    Example("Nobody counted the seats", [draw_swing("A", meters(1), None)], no_verdict("A", "missing_value")),
]
