from loxodrome.rules import Length, mm, nearest_gap

from tests.park.kinds import Post
from words import AtLeast, Result, Skip, check, limit, rule


@rule("post.passage", version=2, severity="warning", trial=True)
def post_passage(
    post: Post,
    min_gap_mm: AtLeast[Length] = limit(
        mm(1000), round_to=mm(1), why="Leave room between the two slides that hang from a shared support."
    ),
) -> Result:
    """Where a post carries two frames, leave room between them all the way along."""
    frames = post.carries
    if len(frames) != 2:
        return Skip("not two frames")
    gaps = nearest_gap(frames[0], frames[1])
    least = gaps.min()
    return check(least.value >= min_gap_mm, at=least.at, beside=least.beside)
