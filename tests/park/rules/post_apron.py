from loxodrome.rules import AtMost, Example, Measured, Place, draw, emit, fails, meters, near, rule

from tests.park.kinds import Pit, Post, Slide


@rule("post.apron", version=1, limit=AtMost("max_pits"), reach=meters(3.1))
def post_apron(post: Post) -> Measured:
    """Keep pits clear of each slide where it passes a post."""
    for slide in near(Slide, post, meters(2)):
        _apron(slide, slide.nearest(post.place()))
    return Measured.nothing()


def _apron(slide: Slide, foot: Place) -> None:
    emit(slide, lambda: Measured(len(near(Pit, foot, meters(1)))).at(foot))


POST = draw(Post, "P", [(0, 0)])
LEFT = draw(Slide, "L", [(-1, -1), (-1, 1)])
RIGHT = draw(Slide, "R", [(1, -1), (1, 1)])
PIT = draw(Pit, "A", [(-1.5, 0), (-2, 0), (-2, 1)])
EXAMPLES = [
    Example("Clear on both sides", [POST, LEFT, RIGHT]),
    Example("A pit beside the left slide", [POST, LEFT, RIGHT, PIT], fails("P@L", 1, at=(-1, 0))),
]
