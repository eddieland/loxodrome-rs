from loxodrome.rules import AtMost, Length, Measured, meters, nearest_gap, rule

from bench.along.kinds import Stream


@rule(
    "along.five",
    version=1,
    limit=AtMost(
        "max_total_mm", Length, value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def along_five(stream: Stream) -> Measured:
    """Least, greatest, mean, share below two meters and fastest change."""
    profile = nearest_gap(stream.left, stream.right)
    least = profile.min()
    lengths = least.value + profile.max().value + profile.mean()
    ratios = profile.share_below(meters(2)) + profile.max_rate()
    return Measured(lengths + meters(ratios)).at(least.at)
