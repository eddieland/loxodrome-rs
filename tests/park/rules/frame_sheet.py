from loxodrome.rules import AtLeast, Example, Measured, NoVerdict, draw, fails, no_verdict, rule

from tests.park.kinds import Frame, Slide


@rule("frame.sheet", version=1, limit=AtLeast("min_posts"))
def frame_sheet(frame: Frame) -> Measured:
    """Check each installation sheet for a post entry."""
    if not frame.knows(Frame.posts):
        raise NoVerdict("missing_link", frame)
    return Measured(frame.written(Frame.posts))


EXAMPLES = [
    Example("Missing sheet", [draw(Slide, "S", [(0, 0), (1, 0)])], no_verdict("S", "missing_link")),
    Example("Blank sheet", [draw(Slide, "S", [(0, 0), (1, 0)], posts=[])], fails("S", 0, at=(0, 0))),
    Example("One entry without its post", [draw(Slide, "S", [(0, 0), (1, 0)], posts=["P"])]),
]
