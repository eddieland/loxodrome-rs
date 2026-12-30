from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.notices.kinds import Notice


@rule(
    "notice.match",
    version=1,
    severity="warning",
    limit=AtMost("maximum", value=0, why="Review every match."),
)
def notice_match(notice: Notice) -> Measured:
    """Score a match with 1 anywhere, 2 more at the start and 4 more at the end."""
    text = notice.words
    part = notice.part
    if part is None:
        return Measured(0).at(notice.place())
    count = 0
    if part in text:
        count += 1
    if text.startswith(part):
        count += 2
    if text.endswith(part):
        count += 4
    return Measured(count).at(notice.place())


EXAMPLES = [
    Example("At both ends", [draw(Notice, "A", [(0, 0)], words="é🦆é", part="é")], fails("A", 7, at=(0, 0))),
    Example("In the middle", [draw(Notice, "A", [(0, 0)], words="a🦆b", part="🦆")], fails("A", 1, at=(0, 0))),
    Example("Different spelling", [draw(Notice, "A", [(0, 0)], words="é", part="é")]),
    Example("Empty phrase", [draw(Notice, "A", [(0, 0)], words="", part="")], fails("A", 7, at=(0, 0))),
    Example("Explicitly none", [draw(Notice, "A", [(0, 0)], words="STOP", part=None)]),
    Example("No phrase", [draw(Notice, "A", [(0, 0)], words="STOP")], no_verdict("A", "missing_value")),
]
