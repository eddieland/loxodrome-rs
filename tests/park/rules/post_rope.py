from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, rule

from tests.park.kinds import Post, Slide, rope


@rule("post.rope", version=1, limit=AtMost("max_rope_m", Length))
def post_rope(post: Post) -> Measured:
    """One rope of 10 m reaches from a post along all that it carries."""
    if not post.carries:
        return Measured.nothing()
    line = rope(post.carries, post.place())
    return Measured(line.length()).at(line.end())


POST = draw(Post, "P", [(0, 0)])
# Drawn towards the post, so a rope takes it the other way.
FIRST = draw(Slide, "S", [(4, 0), (1, 0)], posts=["P"])

EXAMPLES = [
    # 1 m to the first, 3 along it, 3 to the second and 5 along that.
    Example(
        "Too far along two",
        [POST, draw(Slide, "T", [(4, 3), (9, 3)], posts=["P"]), FIRST],
        fails("P", meters(12), at=(9, 3)),
    ),
    Example("Two meters less", [POST, draw(Slide, "T", [(4, 3), (7, 3)], posts=["P"]), FIRST]),
    Example("It carries nothing", [POST, draw(Slide, "S", [(0, 0), (90, 0)], posts=["Q"])]),
]
