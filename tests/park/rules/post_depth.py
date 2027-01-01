from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.park.kinds import Corner, Frame, Post, Slide

HORIZON = 4


@rule("post.depth", version=1, limit=AtMost("max_levels"), horizon=HORIZON)
def post_depth(post: Post) -> Measured:
    """Count the longest chain of corners responsible for a frame on this post."""
    longest = 0
    unknown: Frame | None = None
    for frame in post.carries:
        if not frame.knows(Frame.corner):
            unknown = frame
            continue
        corner = frame.corner
        depth = 0
        while corner is not None:
            depth += 1
            if depth == HORIZON:
                return Measured(depth).lower_bound("horizon", frame)
            if not corner.knows(Corner.part_of):
                unknown = frame
                break
            corner = corner.part_of
        longest = max(longest, depth)
    if unknown is not None:
        return Measured(longest).lower_bound("missing_link", unknown)
    return Measured(longest)


POST = draw(Post, "P", [(0, 0)])
FRAME = draw(Slide, "S", [(0, 0), (1, 0)], posts=["P"], corner="A")
UNKNOWN = draw(Slide, "U", [(0, 0), (0, 1)], posts=["P"])
TWO = [POST, FRAME, draw(Corner, "A", part_of="B")]
END = draw(Corner, "B", part_of=None)
THREE = [*TWO, draw(Corner, "B", part_of="C"), draw(Corner, "C", part_of=None)]
EXAMPLES = [
    Example("Two levels", [*TWO, END]),
    Example("Three levels", THREE, fails("P", 3, at=(0, 0))),
    Example("One branch is enough", [*THREE, UNKNOWN], fails("P", 3, at=(0, 0))),
    Example("The other could be longer", [*TWO, END, UNKNOWN], no_verdict("P", "missing_link")),
    Example("Stop after four", [*TWO, draw(Corner, "B", part_of="A")], fails("P", 4, at=(0, 0))),
    Example("A corner is part of itself", [POST, FRAME, draw(Corner, "A", part_of="A")], fails("P", 4, at=(0, 0))),
]
