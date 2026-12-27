from typing import Any

from loxodrome.rules import AtLeast, Example, Measured, draw, fails, no_verdict, rule
from loxodrome.rules.rule import Drawn

from tests.park.kinds import Corner, Net, Weight


@rule(
    "net.tested",
    version=1,
    limit=AtLeast("min_weight_kg", Weight),
)
def net_tested(net: Net) -> Measured:
    """A net was tested with enough."""
    return Measured(net.tested_with)


CORNERS = [draw(Corner, "old", part_of=None), draw(Corner, "new", part_of="old")]


def _net(**values: Any) -> Drawn:
    return draw(Net, "N", [(0, 0), (4, 0)], **{"corner": None, "age_group": "all", **values})


EXAMPLES = [
    Example("Enough", [_net(tested_with=Weight(199_500, "g"))]),
    Example("Not enough", [_net(tested_with=Weight(199, "kg"))], fails("N", Weight(199, "kg"), at=(0, 0))),
    Example("Toddlers weigh less", [_net(tested_with=Weight(50, "kg"), age_group="toddlers")]),
    Example("Nobody looks in the old corner", [*CORNERS, _net(tested_with=Weight(1, "kg"), corner="old")]),
    Example("But in the new one in it", [*CORNERS, _net(tested_with=Weight(80, "kg"), corner="new")]),
    Example(
        "Where both hold, theirs holds",
        [*CORNERS, _net(tested_with=Weight(19, "kg"), corner="new", age_group="toddlers")],
        fails("N", Weight(19, "kg"), at=(0, 0)),
    ),
    Example(
        "The corner is not on the map", [_net(tested_with=Weight(80, "kg"), corner="new")], no_verdict("N", "schema")
    ),
    Example("Nobody tested it", [_net()], no_verdict("N", "missing_value")),
]
