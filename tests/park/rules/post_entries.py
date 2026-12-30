from loxodrome.rules import AtMost, Example, Measured, draw, fails, incoming, rule

from tests.park.kinds import Post, Slide


@rule("post.entries", version=1, limit=AtMost("max_entries"))
def post_entries(post: Post) -> Measured:
    """Count every mounting on a post and mark the first frame."""
    frames = incoming(post, Post.carries)
    if not frames:
        return Measured(0)
    return Measured(len(frames)).at(frames[0].start())


POST = draw(Post, "P", [(0, 0)])
FIRST = draw(Slide, "Z", [(1, 0), (2, 0)], posts=["P"])
LAST = draw(Slide, "A", [(3, 0), (4, 0)], posts=["P"])
EXAMPLES = [
    Example("No frame", [POST]),
    Example("One mounting", [POST, FIRST]),
    Example("Two on one frame", [POST, draw(Slide, "A", [(3, 0), (4, 0)], posts=["P", "P"])], fails("P", 2, at=(3, 0))),
    Example("First row wins", [POST, FIRST, LAST], fails("P", 2, at=(1, 0))),
]
