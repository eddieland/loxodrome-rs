# two signs in a row
# line 21: two signs in a row. Give check(…) two comparisons: check(low <= x, x <= high)
# seen by mypy: no
from loxodrome.rules import Length, mm

from tests.park.kinds import Frame, Post
from words import AtLeast, AtMost, Result, check, distance, limit, rule


@rule("post.tether", version=1, each=Frame.posts, severity="error")
def post_tether(
    frame: Frame,
    post: Post,
    min_tether_mm: AtLeast[Length] = limit(mm(500), exact=True, why="x"),
    max_tether_mm: AtMost[Length] = limit(
        mm(1500), exact=True, range=(mm(1000), mm(2000)), why="The tether must reach the post"
    ),
) -> Result:
    """How long is the tether from the start of a frame to each post?"""
    tether = distance(frame.start(), post)
    return check(min_tether_mm <= tether <= max_tether_mm, at=post)
