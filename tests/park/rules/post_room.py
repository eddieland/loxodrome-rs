from loxodrome.rules import (
    AtLeast,
    Example,
    Length,
    Measured,
    NoVerdict,
    draw,
    emit,
    fails,
    meters,
    mm,
    near,
    no_verdict,
    rule,
)

from tests.park.kinds import Frame, Post, Slide


@rule("post.room", version=3, limit=AtLeast("min_room_mm", Length), reach=meters(2.1), horizon=meters(2.1))
def post_room(post: Post) -> Measured:
    """Leave room between a post and every frame it does not carry."""
    # Cover the full range of profiles. The engine tests each distance.
    for frame in near(Frame, post, meters(2.1)):
        known = frame.knows(Frame.posts)
        if known and frame.links_to(Frame.posts, post):
            continue
        emit(frame, lambda: Measured(_room(post, frame, known)).at(frame.nearest(post.place())).show(post=post.place()))
    return Measured.nothing()


def _room(post: Post, frame: Frame, known: bool) -> Length:
    if not known:
        raise NoVerdict("missing_link", frame)
    return post.distance_to(frame)


POST = draw(Post, "P", [(0, 0)])
OTHER = draw(Post, "Q", [(9, 0)])

EXAMPLES = [
    Example(
        "Two close frames and one at the limit",
        [
            POST,
            OTHER,
            draw(Slide, "A", [(-1, 1), (1, 1)], posts=["Q"]),
            draw(Slide, "B", [(-1, -1.499), (1, -1.499)], posts=["Q"]),
            draw(Slide, "C", [(-1, 1.5), (1, 1.5)], posts=["Q"]),
        ],
        fails("P@A", mm(1000), at=(0, 1), post=(0, 0)),
        fails("P@B", mm(1499), at=(0, -1.499), post=(0, 0)),
    ),
    Example(
        "One missing list leaves the other finding intact",
        [POST, OTHER, draw(Slide, "A", [(-1, 1), (1, 1)], posts=["Q"]), draw(Slide, "B", [(-1, 1), (1, 1)])],
        fails("P@A", mm(1000), at=(0, 1), post=(0, 0)),
        no_verdict("P@B", "missing_link"),
    ),
    Example("Its own frame", [POST, draw(Slide, "S", [(0, 0), (1, 0)], posts=["P"])]),
]
