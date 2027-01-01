from loxodrome.rules import (
    Below,
    Drawn,
    Example,
    Result,
    below,
    check,
    draw,
    fails,
    limit,
    no_verdict,
    rule,
)

from tests.park.kinds import Post, Slide


@rule("post.load", version=1, severity="warning")
def post_load(post: Post, crowded_at: Below[int] = limit(2, why="They climb on both at once")) -> Result:
    """A post carries few frames for toddlers.

    Frames marked with no age group also count. An omitted age group leaves a gap.
    """
    count = 0
    for frame in post.carries:
        if frame.age_group != "all":
            frame.name_in_finding()
            count += 1
    return check(below(count, crowded_at))


def _slide(id: str, group: str | None) -> Drawn:
    return draw(Slide, id, [(0, 0), (4, 0)], age_group=group, posts=["P"])


POST = draw(Post, "P", [(2, 1)], age_group=None)

EXAMPLES = [
    Example("No frames", [POST]),
    Example("It carries nothing", [POST, draw(Slide, "S", [(0, 0), (4, 0)], age_group=None, posts=["Q"])]),
    Example("One of each", [POST, _slide("S", "toddlers"), _slide("T", "all")]),
    Example("Two for toddlers", [POST, _slide("S", "toddlers"), _slide("T", "toddlers")], fails("P", 2, at=(2, 1))),
    Example("One for nobody", [POST, _slide("S", None), _slide("T", "toddlers")], fails("P", 2, at=(2, 1))),
    Example(
        "Nobody looked",
        [POST, draw(Slide, "S", [(0, 0), (4, 0)], posts=["P"])],
        no_verdict("P", "missing_value"),
    ),
    Example(
        "One toddler slide fastened twice",
        [POST, draw(Slide, "S", [(0, 0), (4, 0)], age_group="toddlers", posts=["P", "P"])],
    ),
]
