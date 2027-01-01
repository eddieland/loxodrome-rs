from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule

from tests.park.kinds import Net, Post, Slide


@rule(
    "slide.gap",
    version=2,
    limit=AtMost("max_gap_mm", Length, value=1000, why="The net runs alongside the slide."),
    severity="warning",
)
def slide_gap(slide: Slide) -> Measured:
    """A frame on the same post stays close at each drawn position of the slide."""
    worst = mm(0)
    at = slide.start()
    beside = at
    for post in slide.posts:
        for frame in post.carries:
            if frame == slide:
                continue
            for place in slide.places():
                gap = place.distance_to(frame)
                if gap > worst:
                    worst, at, beside = gap, place, frame.nearest(place)
    return Measured(worst).at(at).show(beside=beside)


POST = draw(Post, "P", [(0, 0)])
NET = draw(Net, "N", [(0, 0), (4, 0)], posts=["P"])

EXAMPLES = [
    Example("At the limit", [POST, NET, draw(Slide, "S", [(0, 0), (2, 1), (4, 0)], posts=["P"])]),
    Example(
        "A millimeter beyond it in the middle",
        [POST, NET, draw(Slide, "S", [(0, 0), (2, 1.001), (4, 0)], posts=["P"])],
        fails("S", mm(1001), at=(2, 1.001), beside=(2, 0)),
    ),
    Example(
        "Only the start is too far from the net",
        [POST, NET, draw(Slide, "S", [(0, 2), (4, 0)], posts=["P"])],
        fails("S", mm(2000), at=(0, 2), beside=(0, 0)),
    ),
]
