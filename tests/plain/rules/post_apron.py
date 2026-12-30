from loxodrome.rules import (
    AtMost,
    Checked,
    Done,
    Example,
    Place,
    Result,
    check,
    draw,
    emit,
    fails,
    limit,
    meters,
    near,
    rule,
)

from tests.park.kinds import Pit, Post, Slide


@rule(
    "post.apron",
    version=2,
    reach=meters(3.1),
    severity="warning",
)
def post_apron(
    post: Post,
    max_pits: AtMost[int] = limit(0, why="Leave a meter of firm ground for access beside a slide near a post."),
) -> Result:
    """Keep pits clear of each slide where it passes a post."""
    for slide in near(Slide, post, meters(2)):
        emit(slide, lambda: _apron(slide.nearest(post.place()), max_pits))
    return Done()


def _apron(foot: Place, most: AtMost[int]) -> Checked:
    pits = near(Pit, foot, meters(1))
    return check(len(pits) <= most, at=foot)


POST = draw(Post, "P", [(0, 0)])
LEFT = draw(Slide, "L", [(-1, -1), (-1, 1)])
RIGHT = draw(Slide, "R", [(1, -1), (1, 1)])
PIT = draw(Pit, "A", [(-1.5, 0), (-2, 0), (-2, 1)])
EXAMPLES = [
    Example("Clear on both sides", [POST, LEFT, RIGHT]),
    Example("A pit beside the left slide", [POST, LEFT, RIGHT, PIT], fails("P@L", 1, at=(-1, 0))),
]
