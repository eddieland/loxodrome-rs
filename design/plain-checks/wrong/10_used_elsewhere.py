# a limit used anywhere else
# line 20: max_tether_mm is a limit. Compare a reading with it inside check(…)
# seen by mypy: no
from loxodrome.rules import Length, mm

from tests.park.kinds import Frame, Post
from words import AtMost, Result, check, distance, limit, rule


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
    limit_now = max_tether_mm
    return check(tether <= limit_now, at=post)
