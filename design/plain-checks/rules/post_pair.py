from loxodrome.rules import Length, meters, mm, near

from tests.park.kinds import Post
from words import AtLeast, Done, Result, check, distance, emit, limit, rule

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
            emit(other, check(apart >= min_apart_mm, other=other))
    return Done()
