from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.frozen.kinds import Frame, Post, Slide


@rule("frame.posts", version=1, limit=AtMost("max_posts"))
def frame_posts(frame: Frame) -> Measured:
    """Count every post entry on the installation sheet."""
    return Measured(frame.written(Frame.posts))


POST = draw(Post, "P", [(0, 0)])
EXAMPLES = [
    Example("Two entries, one post on the map", [POST, draw(Slide, "S", [(0, 0), (1, 0)], posts=["P", "Q"])]),
    Example(
        "Repeats count", [POST, draw(Slide, "S", [(0, 0), (1, 0)], posts=["P", "Q", "P"])], fails("S", 3, at=(0, 0))
    ),
    Example("No list", [draw(Slide, "S", [(0, 0), (1, 0)])], no_verdict("S", "missing_link")),
]
