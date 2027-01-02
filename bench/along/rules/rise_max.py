from loxodrome.rules import AtMost, Length, Measured, height_above, rule

from bench.along.kinds import Stream


@rule(
    "rise.max",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def rise_max(stream: Stream) -> Measured:
    """One merge as a stand-in for a change."""
    rise = height_above(stream.left, stream.right).max()
    return Measured(rise.value).at(rise.at)
