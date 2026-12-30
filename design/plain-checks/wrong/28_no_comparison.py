# nothing on how it compares, both ways, or `exact=False`
# line 14: max_tether_mm: say how it compares: exact=True, or round_to=mm(1)
# seen by mypy: yes
from loxodrome.rules import Length, mm

from tests.park.kinds import Frame, Post
from words import AtMost, Result, check, distance, limit, rule


@rule("post.tether", version=1, each=Frame.posts, severity="error")
def post_tether(
    frame: Frame,
    post: Post,
    max_tether_mm: AtMost[Length] = limit(mm(1500), range=(mm(1000), mm(2000)), why="The tether must reach the post"),
) -> Result:
    """How long is the tether from the start of a frame to each post?"""
    tether = distance(frame.start(), post)
    return check(tether <= max_tether_mm, at=post)
