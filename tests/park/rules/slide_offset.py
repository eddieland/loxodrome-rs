from loxodrome.rules import AtMost, Example, Length, Measured, draw, emit, fails, mm, rule

from tests.park.kinds import Post, Slide


@rule("slide.offset", version=1, limit=AtMost("max_offset_mm", Length))
def slide_offset(slide: Slide) -> Measured:
    """Measure the offset of each listed post."""
    for post in slide.posts:
        emit(post, lambda: Measured(slide.distance_to(post.place())))
    return Measured.nothing()


EXAMPLES = [
    Example(
        "One post too far",
        [
            draw(Slide, "S", [(0, 0), (1, 0)], posts=["P", "Q"]),
            draw(Post, "P", [(0, 1)]),
            draw(Post, "Q", [(1, 1.001)]),
        ],
        fails("S@Q", mm(1001), at=(0, 0)),
    ),
]
