from loxodrome.rules import (
    AtLeast,
    Example,
    Length,
    Result,
    check,
    distance,
    draw,
    fails,
    limit,
    m,
    mm,
    pairs,
    rule,
)

from tests.park.kinds import Post


@rule("post.pair", version=1, each=pairs(Post, within=m(2)), severity="error")
def post_pair(
    post: Post,
    other: Post,
    min_apart_mm: AtLeast[Length] = limit(
        mm(1000), round_to=mm(1), range=(mm(500), mm(1500)), why="Leave a passage between each pair of posts."
    ),
) -> Result:
    """Leave room between posts. Report a close pair once."""
    return check(distance(post, other) >= min_apart_mm, other=other)


A = draw(Post, "A", [(0, 0)])
EXAMPLES = [
    Example("A meter apart", [A, draw(Post, "B", [(1, 0)])]),
    Example(
        "Two partners",
        [draw(Post, "C", [(-0.8, 0)]), A, draw(Post, "B", [(0.999, 0)])],
        fails("A@B", mm(999), at=(0, 0), other=(0.999, 0)),
        fails("A@C", mm(800), at=(0, 0), other=(-0.8, 0)),
    ),
]
