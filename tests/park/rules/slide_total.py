# Deliberately faulty fixture. Four links send a negative count to the measurement.
from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, meters, mm, no_verdict, rule

from tests.park.kinds import Post, Slide, closest, for_toddlers, how_many, leaning, total


@rule("slide.total", version=1, limit=AtMost("max_total_mm", Length))
def slide_total(slide: Slide) -> Measured:
    """Deliberately faulty fixture. Four links send a negative count to the measurement."""
    posts = leaning(slide, slide.start())
    is_twice = for_toddlers(posts)
    # Below 0 for more than three.
    times = 3 - how_many(posts)
    value = total([mm(100), mm(200)], times, is_twice, slide, 0.5)
    return Measured(value).at(closest(posts, slide.places()).place())


EXAMPLES = [
    Example(
        "Four times and half of its length",
        [draw(Slide, "S", [(0, 0), (2, 0)], posts=["P"]), draw(Post, "P", [(0, 0)], age_group="toddlers")],
        fails("S", mm(2200), at=(0, 0)),
    ),
    Example(
        "Once and half of its length",
        [
            draw(Slide, "S", [(0, 0), (2, 0)], posts=["P", "Q"]),
            draw(Post, "P", [(0, 0)], age_group="toddlers"),
            draw(Post, "Q", [(0, 0)], age_group=None),
        ],
    ),
    Example(
        "Nobody knows for whom",
        [
            draw(Slide, "S", [(0, 0), (2, 0)], posts=["P", "Q"]),
            draw(Post, "P", [(0, 0)], age_group="toddlers"),
            draw(Post, "Q", [(0, 0)]),
        ],
        no_verdict("S", "missing_value"),
    ),
    Example(
        "Longer",
        [
            draw(Slide, "S", [(0, 0), (0, 2), (2, 2)], posts=["P", "P"]),
            draw(Post, "P", [(0, 0)], age_group="all"),
        ],
        fails("S", meters(2.3), at=(0, 0)),
    ),
]
