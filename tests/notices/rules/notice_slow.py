from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.notices.kinds import Notice


@rule(
    "notice.slow",
    version=1,
    severity="warning",
    limit=AtMost("maximum", value=0, why="Review every match."),
)
def notice_slow(notice: Notice) -> Measured:
    """Mark notice boards that say SLOW."""
    return Measured(1 if "SLOW" in notice.words else 0).at(notice.place())


EXAMPLES = [
    Example("In the middle", [draw(Notice, "A", [(0, 0)], words="GO SLOW HERE")], fails("A", 1, at=(0, 0))),
    Example("Lower case", [draw(Notice, "A", [(0, 0)], words="slow")]),
    Example("Blank", [draw(Notice, "A", [(0, 0)], words="")]),
    Example("Unread", [draw(Notice, "A", [(0, 0)])], no_verdict("A", "missing_value")),
]
