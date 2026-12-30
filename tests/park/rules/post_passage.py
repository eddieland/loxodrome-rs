from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, mm, nearest_gap, rule

from tests.park.kinds import Post, Slide


@rule("post.passage", version=2, limit=AtLeast("min_gap_mm", Length))
def post_passage(post: Post) -> Measured:
    """Where a post carries two frames, leave room between them all the way along."""
    frames = post.carries
    if len(frames) != 2:
        return Measured.nothing()
    least = nearest_gap(frames[0], frames[1]).min_pin()
    return Measured(least.value).at(least.at).show(beside=least.beside)


POST = draw(Post, "P", [(0, 0)])
LEFT = draw(Slide, "A", [(0, 0), (4, 0)], posts=["P"])

EXAMPLES = [
    Example(
        "Both arms are equally close",
        [
            POST,
            draw(Slide, "A", [(0.5, 0.5), (0.5, 2)], posts=["P"]),
            draw(Slide, "B", [(0, 0), (0.5, -0.5), (1, 0)], posts=["P"]),
        ],
        fails("P", mm(707), at=(0.5, 0.5), beside=(0, 0)),
    ),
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
]
