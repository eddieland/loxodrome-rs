from loxodrome.rules import AtMost, Length, Measured, meters, paired_gap, rule

from bench.along.kinds import Stream


@rule("paired.five", version=1, limit=AtMost("max_total_mm", Length))
def paired_five(stream: Stream) -> Measured:
    """Least, greatest, mean, share below two meters and fastest change."""
    profile = paired_gap(stream.left, stream.right)
    least = profile.min()
    lengths = least.value + profile.max().value + profile.mean()
    ratios = profile.share_below(meters(2)) + profile.max_rate()
    return Measured(lengths + meters(ratios)).at(least.at)
