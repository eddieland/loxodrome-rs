from loxodrome.rules import AtLeast, Example, Length, Measured, draw, emit, fails, meters, mm, near, rule

from tests.frozen.kinds import Post

SEARCH = meters(2)


@rule("post.pair", version=1, limit=AtLeast("min_apart_mm", Length), reach=SEARCH, horizon=SEARCH)
def post_pair(post: Post) -> Measured:
    """Leave room between posts. Report a close pair once."""
    for other in near(Post, post, SEARCH):
        if post.precedes(other):
            emit(other, Measured(post.place().distance_to(other.place())).show(other=other.place()))
    return Measured.nothing()


A = draw(Post, "A", [(0, 0)])
EXAMPLES = [
    Example("A meter apart", [A, draw(Post, "B", [(1, 0)])]),
    Example(
        "Two partners",
        [draw(Post, "C", [(-0.8, 0)]), A, draw(Post, "B", [(0.999, 0)])],
        fails("A@B", mm(999), at=(0, 0), other=(0.999, 0)),
        fails("A@C", mm(800), at=(0, 0), other=(-0.8, 0)),
    ),
]
