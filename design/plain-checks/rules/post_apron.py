from loxodrome.rules import Place, meters, near

from tests.park.kinds import Pit, Post, Slide
from words import AtMost, Checked, Done, Result, check, emit, limit, rule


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
