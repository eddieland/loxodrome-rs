from loxodrome.rules import AtLeast, Example, Measured, draw, fails, no_verdict, rule

from target.expectations.park.kinds import Frame, Post, Slide


@rule("frame.support", version=1, limit=AtLeast("min_posts"))
def frame_support(frame: Frame) -> Measured:
    """Only a frame for toddlers may stand on a single post."""
    if frame.age_group == "toddlers":
        return Measured.nothing()
    return Measured(len(frame.posts))


P = draw(Post, "P", [(0, 0)])
Q = draw(Post, "Q", [(4, 0)])
LINE = [(0.0, 0.0), (4.0, 0.0)]
EXAMPLES = [
    Example("Two", [P, Q, draw(Slide, "S", LINE, age_group="all", posts=["P", "Q"])]),
    Example("One", [P, draw(Slide, "S", LINE, age_group="all", posts=["P"])], fails("S", 1, at=(0, 0))),
    Example("For toddlers", [P, draw(Slide, "S", LINE, age_group="toddlers", posts=["P"])]),
    Example("No age group", [P, draw(Slide, "S", LINE, age_group=None, posts=["P"])], fails("S", 1, at=(0, 0))),
    Example("Unknown posts", [draw(Slide, "S", LINE, age_group="all")], no_verdict("S", "missing_link")),
    Example("Unknown age", [P, draw(Slide, "S", LINE, posts=["P"])], no_verdict("S", "missing_value")),
]
