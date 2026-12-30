from tests.park.kinds import Corner, Frame, Post
from words import AtMost, Gap, Result, check, limit, rule

HORIZON = 4


@rule("post.depth", version=1, horizon=HORIZON, severity="warning")
def post_depth(
    post: Post,
    max_levels: AtMost[int] = limit(
        2, range=(1, 4), why="Keep the chain of responsible corners short for any repair to a shared post."
    ),
) -> Result:
    """Count the longest chain of corners responsible for a frame on this post."""
    longest = 0
    unknown: Frame | None = None
    for frame in post.carries:
        if not frame.knows(Frame.corner):
            unknown = frame
            continue
        corner = frame.corner
        depth = 0
        while corner is not None:
            depth += 1
            if depth == HORIZON:
                return check(depth <= max_levels, could_grow=Gap("horizon", frame))
            if not corner.knows(Corner.part_of):
                unknown = frame
                break
            corner = corner.part_of
        longest = max(longest, depth)
    if unknown is not None:
        return check(longest <= max_levels, could_grow=Gap("missing_link", unknown))
    return check(longest <= max_levels)
