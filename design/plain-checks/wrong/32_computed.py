# a computed number
# line 15: max_tether_mm: write the number itself, such as mm(1500). The build reads it without running the file
# seen by mypy: no
from loxodrome.rules import Length, mm

from tests.park.kinds import Frame, Post
from words import AtMost, Result, check, distance, limit, rule


@rule("post.tether", version=1, each=Frame.posts, severity="error")
def post_tether(
    frame: Frame,
    post: Post,
    max_tether_mm: AtMost[Length] = limit(
        mm(1000 + 500), exact=True, range=(mm(1000), mm(2000)), why="The tether must reach the post"
    ),
) -> Result:
    """How long is the tether from the start of a frame to each post?"""
    tether = distance(frame.start(), post)
    return check(tether <= max_tether_mm, at=post)
