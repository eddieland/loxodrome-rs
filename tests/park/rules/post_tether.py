from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, no_verdict, rule

from tests.park.kinds import Frame, Post, Slide


@rule("post.tether", version=1, each=Frame.posts, limit=AtMost("max_tether_mm", Length, exact=True))
def post_tether(frame: Frame, post: Post) -> Measured:
    """How long is the tether from the start of a frame to each post?"""
    return Measured(frame.start().distance_to(post.place())).at(post.place())


_slide = draw(Slide, "S", [(0, 0), (0, 2)], posts=["P"])

EXAMPLES = [
    Example("Exactly 1.5 m", [_slide, draw(Post, "P", [(0, 1.5)])], at_limit=("S/P", "max_tether_mm")),
    Example("Just short", [_slide, draw(Post, "P", [(1.4997, 0)])]),
    Example(
        "Just long",
        [_slide, draw(Post, "P", [(1.5003, 0)])],
        fails("S/P", mm(1500.3), at=(1.5003, 0)).within(mm(0.2)),
    ),
    Example("Missing post", [_slide], no_verdict("S/P", "schema")),
]
