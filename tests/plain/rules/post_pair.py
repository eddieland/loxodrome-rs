from loxodrome.rules import (
    AtLeast,
    Done,
    Example,
    Length,
    Result,
    at_least,
    check,
    distance,
    draw,
    emit,
    fails,
    limit,
    meters,
    mm,
    near,
    rule,
)

from tests.park.kinds import Post

SEARCH = meters(2)


@rule("post.pair", version=1, reach=SEARCH, horizon=SEARCH, severity="error")
def post_pair(
    post: Post,
    min_apart_mm: AtLeast[Length] = limit(
        mm(1000), round_to=mm(1), range=(mm(500), mm(1500)), why="Leave a passage between each pair of posts."
    ),
) -> Result:
    """Leave room between posts. Report a close pair once."""
    for other in near(Post, post, SEARCH):
        if post.precedes(other):
            apart = distance(post, other)
            emit(other, check(at_least(apart, min_apart_mm), other=other))
    return Done()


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
