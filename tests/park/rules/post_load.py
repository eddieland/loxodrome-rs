from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Drawn

from tests.park.kinds import Post, Slide


@rule(
    "post.load",
    version=1,
    limit=AtMost("max_frames"),
)
def post_load(post: Post) -> Measured:
    """A post carries few frames for toddlers.

    Those of which nobody knows for whom they are count too.
    """
    count = 0
    for frame in post.carries:
        if frame.age_group != "all":
            frame.name_in_finding()
            count += 1
    return Measured(count)


def _slide(id: str, group: str | None) -> Drawn:
    return draw(Slide, id, [(0, 0), (4, 0)], age_group=group, posts=["P"])


POST = draw(Post, "P", [(2, 1)], age_group=None)

EXAMPLES = [
    Example("Without any frame, nobody knows", [POST], no_verdict("P", "missing_link")),
    Example("It carries nothing", [POST, draw(Slide, "S", [(0, 0), (4, 0)], age_group=None, posts=["Q"])]),
    Example("One of each", [POST, _slide("S", "toddlers"), _slide("T", "all")]),
    Example("Two for toddlers", [POST, _slide("S", "toddlers"), _slide("T", "toddlers")], fails("P", 2, at=(2, 1))),
    Example("One for nobody", [POST, _slide("S", None), _slide("T", "toddlers")], fails("P", 2, at=(2, 1))),
    Example(
        "Nobody looked",
        [POST, draw(Slide, "S", [(0, 0), (4, 0)], posts=["P"])],
        no_verdict("P", "missing_value"),
    ),
]
