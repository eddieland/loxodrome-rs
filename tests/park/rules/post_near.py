from typing import Any

from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, mm, no_verdict, rule
from loxodrome.rules.rule import Drawn

from tests.park.kinds import Frame, Post, Slide


@rule(
    "post.near",
    version=3,
    each=Frame.posts,
    limit=AtMost("max_gap_mm", Length),
)
def post_near(frame: Frame, post: Post) -> Measured:
    """A post stands near what it carries."""
    near = frame.nearest(post.place())
    return Measured(near.distance_to(post.place())).at(post.place()).show(near=near)


def _slide(**values: Any) -> Drawn:
    return draw(Slide, "S", [(0, 0), (4, 0)], **{"age_group": None, "posts": ["P"], **values})


def _post(gap: float, **values: Any) -> Drawn:
    return draw(Post, "P", [(2, gap)], **{"age_group": None, **values})


EXAMPLES = [
    Example("Half a meter", [_slide(), _post(0.5)]),
    Example("A little more", [_slide(), _post(0.6)], fails("S/P", mm(600), at=(2, 0.6), near=(2, 0))),
    Example(
        "The stricter limit of both", [_slide(), _post(0.3, age_group="toddlers")], fails("S/P", mm(300), at=(2, 0.3))
    ),
    Example("Twice linked", [_slide(posts=["P", "P"]), _post(1)], *[fails("S/P", meters(1), at=(2, 1))] * 2),
    Example(
        "Far away",
        [draw(Slide, "S", [(0, -15_000), (4, -15_000)], age_group=None, posts=["P"]), _post(15_000)],
        no_verdict("S/P", "too_short"),
    ),
    Example("No post is given", [_slide(posts=[])], no_verdict("S", "missing_link")),
    Example("The post is not there", [_slide()], no_verdict("S/P", "missing_thing")),
    Example(
        "Nobody knows for whom",
        [draw(Slide, "S", [(0, 0), (4, 0)], posts=["P"]), _post(0.3)],
        no_verdict("S/P", "missing_value"),
    ),
]
