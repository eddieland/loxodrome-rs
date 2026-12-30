# the wrong word
# line 20: max_tether_mm is AtMost, so write at_most(…), not at_least(…)
# seen by mypy: yes
from loxodrome.rules import Length, mm

from tests.park.kinds import Frame, Post
from words import AtMost, Result, at_least, check, distance, limit, rule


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
    return check(at_least(tether, max_tether_mm), at=post)
