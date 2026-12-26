from loxodrome.rules import AtMost, Length, Measured, paired_gap, rule

from bench.along.kinds import Stream


@rule("paired.one", version=1, limit=AtMost("max_total_mm", Length))
def paired_one(stream: Stream) -> Measured:
    """The least gap between two banks."""
    profile = paired_gap(stream.left, stream.right)
    least = profile.min()
    return Measured(least.value).at(least.at)
