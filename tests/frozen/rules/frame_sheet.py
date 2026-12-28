from loxodrome.rules import Above, Example, Measured, draw, fails, no_verdict, rule

from tests.frozen.kinds import Frame, Slide


@rule("frame.sheet", version=1, limit=Above("blank_at"))
def frame_sheet(frame: Frame) -> Measured:
    """Require at least one page in the installation sheet."""
    return Measured(frame.pages)


LINE = [(0.0, 0.0), (1.0, 0.0)]
EXAMPLES = [
    Example("Missing count", [draw(Slide, "S", LINE)], no_verdict("S", "missing_value")),
    Example("Blank sheet", [draw(Slide, "S", LINE, pages=0)], fails("S", 0, at=(0, 0))),
    Example("One page", [draw(Slide, "S", LINE, pages=1)]),
]
