# no number
# line 14: max_tether_mm has no number. Give it a default: limit(…)
# seen by mypy: no
from loxodrome.rules import Length

from tests.park.kinds import Frame, Post
from words import AtMost, Result, check, distance, rule


@rule("post.tether", version=1, each=Frame.posts, severity="error")
def post_tether(
    frame: Frame,
    post: Post,
    max_tether_mm: AtMost[Length],
) -> Result:
    """How long is the tether from the start of a frame to each post?"""
    tether = distance(frame.start(), post)
    return check(tether <= max_tether_mm, at=post)
