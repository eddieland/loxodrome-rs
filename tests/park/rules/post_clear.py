from loxodrome.rules import (
    AtLeast,
    Example,
    Length,
    Measured,
    draw,
    fails,
    meters,
    mm,
    near,
    no_verdict,
    rule,
)

from tests.park.kinds import Frame, Net, Post, Slide


@rule(
    "post.clear",
    version=5,
    limit=AtLeast("min_room_mm", Length),
    reach=meters(2),
    horizon=meters(2),
)
def post_clear(post: Post) -> Measured:
    """A post stands apart from other posts and from what it does not carry."""
    place = post.place()
    # The post itself is there too.
    if len(near(Post, place, mm(300))) > 1:
        return Measured(mm(0)).at(place)
    # On a tie, near visits frames in id order. The first free frame gets the pin.
    for frame in near(Frame, post, meters(2)):
        if frame.links_to(Frame.posts, post):
            continue
        frame.name_in_finding()
        return Measured(post.distance_to(frame)).at(frame.nearest(place))
    return Measured.nothing()


EXAMPLES = [
    Example(
        "Fuzz ids seed 61 case 32",
        [
            draw(Net, "u0003", [(0, 0), (0.0001, 0)]),
            draw(Slide, "u0002", [(0, 0), (0.0001, 0)], posts=["u0001"]),
            draw(Post, "u0001", [(0, 0.4999)]),
            draw(Post, "u0000", [(0, 0)]),
        ],
        fails("u0000", mm(0), at=(0, 0)),
        no_verdict("u0001", "missing_link"),
        north_up=True,
    ),
    Example(
        "A missing list comes first in a tie",
        [
            draw(Post, "P", [(0, 0)]),
            draw(Post, "Q", [(9, 0)]),
            draw(Net, "A", [(-1, 0), (1, 0)]),
            draw(Slide, "B", [(-1, 0), (1, 0)], posts=["Q"]),
        ],
        no_verdict("P", "missing_link"),
    ),
    Example(
        "Filling in the first list reveals the finding",
        [
            draw(Post, "P", [(0, 0)]),
            draw(Post, "Q", [(9, 0)]),
            draw(Net, "A", [(-1, 0), (1, 0)], posts=["P"]),
            draw(Slide, "B", [(-1, 0), (1, 0)], posts=["Q"]),
        ],
        fails("P", mm(0), at=(0, 0)),
    ),
    Example(
        "One carried and one unknown block a farther fault",
        [
            draw(Post, "P", [(0, 0)]),
            draw(Post, "Q", [(9, 0)]),
            draw(Net, "A", [(-1, 0), (1, 0)], posts=["P"]),
            draw(Slide, "B", [(-1, 0), (1, 0)]),
            draw(Slide, "C", [(-1, 1), (1, 1)], posts=["Q"]),
        ],
        no_verdict("P", "missing_link"),
    ),
    Example(
        "Both carried so the next distance counts",
        [
            draw(Post, "P", [(0, 0)]),
            draw(Post, "Q", [(9, 0)]),
            draw(Net, "A", [(-1, 0), (1, 0)], posts=["P"]),
            draw(Slide, "B", [(-1, 0), (1, 0)], posts=["P"]),
            draw(Slide, "C", [(-1, 1), (1, 1)], posts=["Q"]),
        ],
        fails("P", mm(1000), at=(0, 1)),
    ),
    Example(
        "Just inside the post search",
        [draw(Post, "P", [(0, 0)]), draw(Post, "Q", [(0, 0.2995)])],
        fails("P", mm(0), at=(0, 0)),
        fails("Q", mm(0), at=(0, 0.2995)),
    ),
    Example("Just outside the post search", [draw(Post, "P", [(0, 0)]), draw(Post, "Q", [(0, 0.3005)])]),
    Example(
        "The nearest one of any kind that it does not carry",
        [
            draw(Post, "P", [(0, 0)]),
            draw(Slide, "S", [(0, 0), (4, 0)], posts=["P"]),
            draw(Net, "N", [(-1, 1), (1, 1)], posts=["Q"]),
            draw(Slide, "T", [(-1, -1.4), (1, -1.4)], posts=["Q"]),
            draw(Post, "Q", [(-9, 0)]),
        ],
        fails("P", mm(1000), at=(0, 1)),
    ),
    Example(
        "Far enough, and beyond what it looks at",
        [
            draw(Post, "P", [(0, 0)]),
            draw(Net, "N", [(-1, 1.6), (1, 1.6)], posts=["Q"]),
            draw(Slide, "T", [(-1, -3), (1, -3)], posts=["Q"]),
            draw(Post, "Q", [(-9, 0)]),
        ],
    ),
    Example(
        "Two posts in one place",
        [draw(Post, "P", [(0, 0)]), draw(Post, "Q", [(0.2, 0)])],
        fails("P", mm(0), at=(0, 0)),
        fails("Q", mm(0), at=(0.2, 0)),
    ),
]
