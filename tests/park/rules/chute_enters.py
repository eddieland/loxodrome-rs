from loxodrome.rules import AtMost, Drawn, Example, Length, Measured, draw, fails, meters, mm, rule

from tests.park.kinds import Chute, Pit, border_nearest, crossings, left_of, length_before, own_crossings, place_along


@rule("chute.enters", version=1, limit=AtMost("max_drop_mm", Length))
def chute_enters(chute: Chute) -> Measured:
    """A chute goes down little on the meter after it comes over its pit.

    If it never does, the place that is nearest to the pit counts. One that crosses itself, or that swings out by more
    than 3 m there, is for others to look at.
    """
    if len(own_crossings(chute)) > 0:
        return Measured.nothing()
    pit = chute.into
    place = chute.nearest(border_nearest(pit, chute.end()))
    for over in crossings(chute, pit):
        place = over
        break
    swing = left_of(chute.start(), chute.end(), place)
    if swing is None or abs(swing) > meters(3):
        return Measured.nothing()
    after = place_along(chute, length_before(chute, place) + meters(1))
    if after is None:
        after = chute.end()
    return Measured(chute.geometry.height_at(place) - chute.geometry.height_at(after)).at(place)


def chute(at: list[tuple[float, float]], heights: list[float]) -> Drawn:
    """From the west."""
    return draw(Chute, "C", geometry=[(*xy, meters(z)) for xy, z in zip(at, heights, strict=True)], into="P")


PIT = draw(Pit, "P", [(6, -1), (12, -1), (12, 1), (6, 1)])

EXAMPLES = [
    Example("Half a meter on each", [chute([(0, 0), (8, 0)], [4, 0]), PIT]),
    Example("One on each", [chute([(0, 0), (4, 0), (8, 0)], [4, 4, 0]), PIT], fails("C", mm(1000), at=(6, 0))),
    Example("It ends before", [chute([(0, 0), (4, 0), (5, 0)], [1, 1, 0]), PIT]),
    Example("Its end lies on the border", [chute([(0, 0), (6, 0)], [6, 0]), PIT]),
    Example(
        "It goes through twice",
        [chute([(0, 0), (6.5, 0), (6.5, 2)], [13, 0, 0]), PIT],
        fails("C", mm(1000), at=(6, 0)),
    ),
    Example("It passes 2 m beside the pit", [chute([(0, 3), (9, 3), (9, 4)], [9, 0, 0]), PIT]),
    Example("It swings out", [chute([(0, 0), (6.5, 0), (6.5, 9)], [9, 9, 0]), PIT]),
    Example("Over itself", [chute([(0, 0), (8, 0), (8, 3), (4, 3), (4, -3)], [9, 7, 5, 3, 0]), PIT]),
    Example(
        "Only half a meter remains over the pit",
        [chute([(5.5, 0), (6.5, 0)], [2, 0]), PIT],
        fails("C", mm(1000), at=(6, 0)),
    ),
    Example(
        "It doubles back with no pit recorded",
        [draw(Chute, "C", geometry=[(0, 0, mm(0)), (1, 0, mm(0)), (0, 0, mm(0))])],
    ),
]
