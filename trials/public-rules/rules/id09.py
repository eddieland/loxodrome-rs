from kinds import Feature
from loxodrome.rules import AtMost, Example, Measured, NoVerdict, draw, fails, no_verdict, rule


@rule("trial.id09", version=1, limit=AtMost("max_saved_requests"))
def id09(feature: Feature) -> Measured:
    """A saved feature still requests help if a nonempty fixme survives.

    Read the saved value even for an empty current tag. An unavailable
    base and a new feature both give no verdict.
    """
    if feature.status == "created":
        raise NoVerdict("missing_value", "base_fixme")
    current = feature.fixme
    if feature.status != "unchanged" and feature.base_fixme == "":
        return Measured(0)
    if current == "":
        return Measured(0)
    return Measured(1)


POINT = [(0.0, 0.0)]

EXAMPLES = [
    Example("G: Newly requested help", [draw(Feature, "7", POINT, status="edited", base_fixme="", fixme="A")]),
    Example(
        "B: Changed wording still requests help",
        [draw(Feature, "7", POINT, status="edited", base_fixme="A", fixme="B")],
        fails("7", 1, at=(0, 0)),
    ),
    Example(
        "M: Unavailable base",
        [draw(Feature, "7", POINT, status="edited", fixme="A")],
        no_verdict("7", "missing_value"),
    ),
    Example(
        "A new feature has no saved version",
        [draw(Feature, "-1", POINT, status="created", fixme="A")],
        no_verdict("-1", "missing_value"),
    ),
    Example(
        "A new feature with no request still has no saved version",
        [draw(Feature, "-1", POINT, status="created", fixme="")],
        no_verdict("-1", "missing_value"),
    ),
    Example(
        "An unchanged feature still needs help",
        [draw(Feature, "7", POINT, status="unchanged", fixme="A")],
        fails("7", 1, at=(0, 0)),
    ),
    Example("An unchanged feature needs no help", [draw(Feature, "7", POINT, status="unchanged", fixme="")]),
    Example("Request removed", [draw(Feature, "7", POINT, status="edited", base_fixme="A", fixme="")]),
    Example(
        "Another property changed, request unchanged",
        [draw(Feature, "7", POINT, status="edited", base_fixme="A", fixme="A")],
        fails("7", 1, at=(0, 0)),
    ),
    Example(
        "Empty current tag does not supply the missing base",
        [draw(Feature, "7", POINT, status="edited", fixme="")],
        no_verdict("7", "missing_value"),
    ),
    Example(
        "Creation wins over stray saved text",
        [draw(Feature, "7", POINT, status="created", base_fixme="A", fixme="B")],
        no_verdict("7", "missing_value"),
    ),
]
