from loxodrome.rules import AtMost, Example, Length, Measured, draw, emit, fails, mm, rule

from tests.park.kinds import Post, Slide


@rule("slide.offset", version=2, limit=AtMost("max_offset_mm", Length))
def slide_offset(slide: Slide) -> Measured:
    """Measure the offset once per distinct post, even on a repeated link."""
    seen: list[Post] = []
    for post in slide.posts:
        if post in seen:
            continue
        seen.append(post)
        emit(post, lambda: Measured(slide.distance_to(post.place())))
    return Measured.nothing()


EXAMPLES = [
    Example(
        "Fuzz stop seed 61 case 0",
        [draw(Slide, "t2_2", [(0, 0), (0, 0.0001)], posts=["t3_0", "t3_0"]), draw(Post, "t3_0", [(0, 0)])],
        north_up=True,
    ),
    Example(
        "One post too far",
        [
            draw(Slide, "S", [(0, 0), (1, 0)], posts=["P", "Q", "P", "Q"]),
            draw(Post, "P", [(0, 1)]),
            draw(Post, "Q", [(1, 1.001)]),
        ],
        fails("S@Q", mm(1001), at=(0, 0)),
    ),
    Example(
        "The only post is two meters away",
        [draw(Slide, "S", [(0, 0), (1, 0)], posts=["P"]), draw(Post, "P", [(0, 2)])],
        fails("S@P", mm(2000), at=(0, 0)),
    ),
]
