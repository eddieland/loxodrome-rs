from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

from tests.park.kinds import Permit


@rule("permit.signed", version=1, limit=AtMost("max_unsigned"))
def permit_signed(permit: Permit) -> Measured:
    """Has the inspector signed the permit?"""
    return Measured(int(not permit.signed))


EXAMPLES = [
    Example("Signed", [draw(Permit, "P", signed=True)]),
    Example("Unsigned", [draw(Permit, "P", signed=False)], fails("P", 1)),
    Example("Unknown", [draw(Permit, "P")], no_verdict("P", "missing_value")),
]
