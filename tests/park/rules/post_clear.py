from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, meters, mm, near, rule

from tests.park.kinds import Frame, Net, Post, Slide


@rule(
    "post.clear",
    version=1,
    limit=AtLeast("min_room_mm", Length),
    reach=meters(2),
)
def post_clear(post: Post) -> Measured:
    """A post stands apart from other posts and from what it does not carry."""
    place = post.place()
    # The post itself is there too.
    if len(near(Post, place, mm(300))) > 1:
        return Measured(mm(0)).at(place)
    for frame in near(Frame, post, meters(2)):
        if not frame.links_to(Frame.posts, post):
            frame.name_in_finding()
            return Measured(frame.distance_to(place)).at(frame.nearest(place))
    return Measured.nothing()


EXAMPLES = [
    Example(
        "The nearest one of any kind that it does not carry",
        [
            draw(Post, "P", at=[(0, 0)]),
            draw(Slide, "S", at=[(0, 0), (4, 0)], posts=["P"]),
            draw(Net, "N", at=[(-1, 1), (1, 1)], posts=["Q"]),
            draw(Slide, "T", at=[(-1, -1.4), (1, -1.4)], posts=["Q"]),
            draw(Post, "Q", at=[(-9, 0)]),
        ],
        fails("P", mm(1000), at=(0, 1)),
    ),
    Example(
        "Far enough, and beyond what it looks at",
        [
            draw(Post, "P", at=[(0, 0)]),
            draw(Net, "N", at=[(-1, 1.6), (1, 1.6)], posts=["Q"]),
            draw(Slide, "T", at=[(-1, -3), (1, -3)], posts=["Q"]),
            draw(Post, "Q", at=[(-9, 0)]),
        ],
    ),
    Example(
        "Two posts in one place",
        [draw(Post, "P", at=[(0, 0)]), draw(Post, "Q", at=[(0.2, 0)])],
        fails("P", mm(0), at=(0, 0)),
        fails("Q", mm(0), at=(0.2, 0)),
    ),
]
