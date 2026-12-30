from loxodrome.rules import (
    AtLeast,
    Drawn,
    Example,
    Length,
    Line,
    Measured,
    NoVerdict,
    Place,
    draw,
    fails,
    line_through,
    mm,
    no_verdict,
    rule,
)

from tests.park.kinds import Kerb, Walk, place_along


@rule("walk.middle", version=1, limit=AtLeast("min_length_mm", Length))
def walk_middle(walk: Walk) -> Measured:
    """Mark a short walk halfway between the middles of its kerbs."""
    left, right = walk.left, walk.right
    for side in [left, right]:
        if all(side.start().distance_to(p) == mm(0) for p in side.places()):
            raise NoVerdict("too_short", side)
    across = line_through([_half(left), _half(right)])
    return Measured((left.length() + right.length()) * 0.5).at(_half(across))


def _half(line: Line) -> Place:
    middle = place_along(line, line.length() * 0.5)
    if middle is None:
        raise NoVerdict("too_short", line)
    return middle


def _walk(length: float, width: float = 3) -> list[Drawn]:
    return [
        draw(Walk, "W", [(0, width / 2), (length, width / 2)], left="WL", right="WR", kerb=["WL", "WR"]),
        draw(Kerb, "WL", [(0, width), (length, width)]),
        draw(Kerb, "WR", [(0, 0), (length, 0)]),
    ]


EXAMPLES = [
    Example("Just long enough", _walk(3)),
    Example("One millimetre short", _walk(2.999), fails("W", mm(2999), at=(1.4995, 1.5))),
    Example("Two metres", _walk(2), fails("W", mm(2000), at=(1, 1.5))),
    Example("Coincident middles", _walk(3, 0), no_verdict("W", "too_short")),
]
