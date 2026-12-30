from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.signs.kinds import Sign


@rule("sign.match", version=1, limit=AtMost("maximum"))
def sign_match(sign: Sign) -> Measured:
    """Score a match with 1 anywhere, 2 more at the start and 4 more at the end."""
    text = sign.words
    part = sign.part
    if part is None:
        return Measured(0).at(sign.place())
    count = 0
    if part in text:
        count += 1
    if text.startswith(part):
        count += 2
    if text.endswith(part):
        count += 4
    return Measured(count).at(sign.place())


EXAMPLES = [
    Example("At both ends", [draw(Sign, "A", [(0, 0)], words="é🦆é", part="é")], fails("A", 7, at=(0, 0))),
    Example("In the middle", [draw(Sign, "A", [(0, 0)], words="a🦆b", part="🦆")], fails("A", 1, at=(0, 0))),
    Example("Different spelling", [draw(Sign, "A", [(0, 0)], words="é", part="é")]),
    Example("Empty phrase", [draw(Sign, "A", [(0, 0)], words="", part="")], fails("A", 7, at=(0, 0))),
    Example("Explicitly none", [draw(Sign, "A", [(0, 0)], words="STOP", part=None)]),
    Example("No phrase", [draw(Sign, "A", [(0, 0)], words="STOP")], no_verdict("A", "missing_value")),
]
