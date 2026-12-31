from loxodrome.rules import AtMost, Example, Length, Result, check, draw, fails, limit, mm, rule

from tests.park.kinds import Pit


@rule("pit.sides", version=2, severity="warning")
def pit_sides(
    pit: Pit,
    max_side_mm: AtMost[Length] = limit(mm(3000), round_to=mm(1), why="Whoever stands beside it reaches a child in it"),
) -> Result:
    """No side of a pit is too long, from one corner to the next."""
    corners = pit.places()
    longest = Length.zero()
    begin = corners[-1]
    before = corners[-1]  # The last corner is joined to the first.
    for corner in corners:
        side = before.distance_to(corner)
        if side > longest:
            longest = side
            begin = before
        before = corner
    return check(longest <= max_side_mm, at=begin)


EXAMPLES = [
    Example("3 m, back to the first corner", [draw(Pit, "P", [(0, 0), (2, 0), (2, 3), (0, 3)])]),
    Example(
        "1 mm more, only from the last corner to the first",
        [draw(Pit, "P", [(0, 0), (2, 1), (0, 3.001)])],
        fails("P", mm(3001), at=(0, 3.001)),
    ),
    Example("1 mm more on the way", [draw(Pit, "P", [(0, 0), (3.001, 0), (1, 2)])], fails("P", mm(3001), at=(0, 0))),
]
