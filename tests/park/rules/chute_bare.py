from loxodrome.rules import AtMost, Example, Measured, draw, fails, meters, mm, near_if_covered, rule

from tests.park.kinds import Chute, Post, place_along


@rule("chute.bare", version=1, limit=AtMost("max_bare"), reach=meters(1))
def chute_bare(chute: Chute) -> Measured:
    """Count metre marks with no post within a metre, starting at zero."""
    bare = 0
    distance = meters(0)
    # Allow one map grid step for the last mark.
    end = chute.length() + mm(0.1)
    while distance <= end:
        mark = place_along(chute, distance)
        if mark is None:
            mark = chute.end()
        posts = near_if_covered(Post, mark, meters(1))
        if posts is None:
            return Measured(bare).so_far()
        if len(posts) == 0:
            bare += 1
        distance = distance + meters(1)
    return Measured(bare)


EXAMPLES = [
    Example("One post covers two of seven marks", [draw(Chute, "C", [(0, 0), (6, 0)]), draw(Post, "P", [(0.5, 0)])]),
    Example("A millimetre short of the sixth mark", [draw(Chute, "C", [(0, 0), (4.999, 0)])]),
    Example("Six bare marks", [draw(Chute, "C", [(0, 0), (5, 0)])], fails("C", 6, at=(0, 0))),
    Example("Both ends count", [draw(Chute, "C", [(0, 0), (20, 0)])], fails("C", 21, at=(0, 0))),
]
