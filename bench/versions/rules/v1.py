"""Copy into a park project. This is the invented predecessor to post.near."""

from kinds import Frame, Post, Slide
from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule


@rule("post.near", version=1, each=Frame.posts, limit=AtMost("max_gap_mm", Length))
def post_near(frame: Frame, post: Post) -> Measured:
    """Check each support against the first point of the frame."""
    return Measured(frame.start().distance_to(post.place())).at(post.place()).show(near=frame.start())


SLIDE = draw(Slide, "S", [(0, 0), (2, 0)], posts=["P"])
EXAMPLES = [
    Example("At the limit", [SLIDE, draw(Post, "P", [(0, 0.5)])]),
    Example("Just over", [SLIDE, draw(Post, "P", [(0, 0.501)])], fails("S/P", mm(501), at=(0, 0.501), near=(0, 0))),
]
