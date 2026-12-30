from loxodrome.rules import (
    AtMost,
    Example,
    Length,
    Result,
    check,
    distance,
    draw,
    fails,
    limit,
    mm,
    no_verdict,
    rule,
)

from tests.park.kinds import Frame, Post, Slide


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
    return check(tether <= max_tether_mm, at=post)


_slide = draw(Slide, "S", [(0, 0), (0, 2)], posts=["P"])

EXAMPLES = [
    Example("Just short", [_slide, draw(Post, "P", [(1.4997, 0)])]),
    Example(
        "Just long",
        [_slide, draw(Post, "P", [(1.5003, 0)])],
        fails("S/P", mm(1500.3), at=(1.5003, 0)).within(mm(0.2)),
    ),
    Example("Missing post", [_slide], no_verdict("S/P", "schema")),
]
