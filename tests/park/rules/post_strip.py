from loxodrome.rules import AtMost, Drawn, Example, Measured, draw, fails, rule

from tests.park.kinds import Post, Slide, strip_crossings


@rule("post.strip", version=1, limit=AtMost("max_crossings"))
def post_strip(post: Post) -> Measured:
    """Two frames carried by a post must enclose one simple strip."""
    sides = post.carries
    if len(sides) != 2:
        return Measured.nothing()
    places = strip_crossings(sides[0], sides[1])
    if not places:
        return Measured(0)
    return Measured(len(places)).at(places[0])


def _strip(*right: tuple[float, float]) -> list[Drawn]:
    return [
        draw(Post, "P", [(0, 0)]),
        draw(Slide, "L", [(0, 0), (0, 1)], posts=["P"]),
        draw(Slide, "R", list(right), posts=["P"]),
    ]


EXAMPLES = [
    Example("One frame", [draw(Post, "P", [(0, 0)]), draw(Slide, "L", [(0, 0), (0, 1)], posts=["P"])]),
    Example("Straight strip", _strip((1, 0), (1, 1))),
    Example("The sides cross", _strip((1, 0), (-1, 1)), fails("P", 1, at=(0, 0.5))),
    Example("The far join cuts the right side", _strip((1, 0), (1, 1.1), (1.1, 0.9)), fails("P", 1, at=(1, 0.9091))),
    Example("The near join cuts the right side", _strip((1.1, 0.1), (1, -0.1), (1, 1)), fails("P", 1, at=(1, 0.0909))),
    Example("The sides share both corners", _strip((0, 0), (1, 0.5), (0, 1))),
    Example("Opposite directions cross the joins", _strip((1, 1), (1, 0)), fails("P", 1, at=(0.5, 0.5))),
    Example("One side drawn twice", _strip((0, 0), (0, 1)), fails("P", 2, at=(0, 0))),
    Example(
        "One side fastened twice", [draw(Post, "P", [(0, 0)]), draw(Slide, "L", [(0, 0), (0, 1)], posts=["P", "P"])]
    ),
]
