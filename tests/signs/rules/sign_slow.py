from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.signs.kinds import Sign


@rule("sign.slow", version=1, limit=AtMost("maximum"))
def sign_slow(sign: Sign) -> Measured:
    """Mark signs that say SLOW."""
    return Measured(1 if "SLOW" in sign.words else 0).at(sign.place())


EXAMPLES = [
    Example("In the middle", [draw(Sign, "A", [(0, 0)], words="GO SLOW HERE")], fails("A", 1, at=(0, 0))),
    Example("Lower case", [draw(Sign, "A", [(0, 0)], words="slow")]),
    Example("Blank", [draw(Sign, "A", [(0, 0)], words="")]),
    Example("Unread", [draw(Sign, "A", [(0, 0)])], no_verdict("A", "missing_value")),
]
