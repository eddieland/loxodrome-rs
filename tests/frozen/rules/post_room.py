from loxodrome.rules import (
    AtLeast,
    Example,
    Length,
    Measured,
    draw,
    emit,
    fails,
    meters,
    mm,
    near,
    no_verdict,
    rule,
)

from tests.frozen.kinds import Frame, Post, Slide


@rule("post.room", version=4, limit=AtLeast("min_room_mm", Length), reach=meters(2.1), horizon=meters(2.1))
def post_room(post: Post) -> Measured:
    """Leave room between a post and every frame it does not carry."""
    # Cover the full range of profiles. The engine tests each distance.
    for frame in near(Frame, post, meters(2.1)):
        if not frame.knows(Frame.posts) or frame.written(Frame.posts) == 0:
            emit(frame, lambda: Measured(post.distance_to(frame)).lower_bound("missing_link", frame))
        elif not frame.links_to(Frame.posts, post):
            emit(
                frame, lambda: Measured(post.distance_to(frame)).at(frame.nearest(post.place())).show(post=post.place())
            )
    return Measured.nothing()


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
        "Missing and empty lists leave the other finding intact",
        [
            POST,
            OTHER,
            draw(Slide, "A", [(-1, 1), (1, 1)], posts=["Q"]),
            draw(Slide, "B", [(-1, 1), (1, 1)]),
            draw(Slide, "C", [(-1, 1), (1, 1)], posts=[]),
        ],
        fails("P@A", mm(1000), at=(0, 1), post=(0, 0)),
        no_verdict("P@B", "missing_link"),
        no_verdict("P@C", "missing_link"),
    ),
    Example("Far enough even if free", [POST, draw(Slide, "S", [(-1, 1.6), (1, 1.6)])]),
    Example("Its own frame", [POST, draw(Slide, "S", [(0, 0), (1, 0)], posts=["P"])]),
]
