from loxodrome.rules import AtMost, Length, Measured, height_above, paired_gap, rule

from bench.along.kinds import Stream


@rule(
    "rise.width",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def rise_width(stream: Stream) -> Measured:
    """Open both profiles needed for tilt."""
    rise = height_above(stream.left, stream.right).max()
    width = paired_gap(stream.left, stream.right).min()
    return Measured(rise.value + width.value).at(rise.at)
