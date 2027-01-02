from loxodrome.rules import (
    AtLeast,
    Example,
    Length,
    Result,
    Skip,
    check,
    draw,
    fails,
    limit,
    mm,
    nearest_gap,
    rule,
)

from tests.park.kinds import Post, Slide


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


POST = draw(Post, "P", [(0, 0)])
LEFT = draw(Slide, "A", [(0, 0), (4, 0)], posts=["P"])

EXAMPLES = [
    Example("No frames", [POST]),
    Example("At the limit", [POST, LEFT, draw(Slide, "B", [(4, 1), (0, 1)], posts=["P"])]),
    Example(
        "A millimeter too little at the start",
        [POST, LEFT, draw(Slide, "B", [(4, 2), (0, 0.999)], posts=["P"])],
        fails("P", mm(999), at=(0, 0), beside=(0, 0.999)),
    ),
    Example(
        "They cross between drawn places",
        [POST, LEFT, draw(Slide, "B", [(4, 1), (0, -1)], posts=["P"])],
        fails("P", mm(0), at=(2, 0), beside=(2, 0)),
    ),
    Example(
        "A detour before the pinch",
        [
            POST,
            draw(Slide, "A", [(0, 0), (12, 0)], posts=["P"]),
            draw(Slide, "B", [(0, 2), (2, 2), (2, 8), (4, 8), (4, 2), (9, 0.5), (12, 2)], posts=["P"]),
        ],
        fails("P", mm(500), at=(9, 0), beside=(9, 0.5)),
    ),
    Example("One frame", [POST, LEFT]),
    Example("One frame fastened twice", [POST, draw(Slide, "A", [(0, 0), (4, 0)], posts=["P", "P"])]),
]
