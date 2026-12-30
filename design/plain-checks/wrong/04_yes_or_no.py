# used as yes or no: `if`, `while`, `not`, `x if … else y`, `assert`
# line 20: a comparison with the limit max_tether_mm is no yes or no. Return check(…) and let the engine decide
# seen by mypy: no
from loxodrome.rules import Length, mm

from tests.park.kinds import Frame, Post
from words import AtMost, Fail, Pass, Result, distance, limit, rule


@rule("post.tether", version=1, each=Frame.posts, severity="error")
def post_tether(
    frame: Frame,
    post: Post,
    max_tether_mm: AtMost[Length] = limit(
        mm(1500), exact=True, range=(mm(1000), mm(2000)), why="The tether must reach the post"
    ),
) -> Result:
    """How long is the tether from the start of a frame to each post?"""
    tether = distance(frame.start(), post)
    if tether <= max_tether_mm:
        return Pass()
    return Fail("too long", at=post)
