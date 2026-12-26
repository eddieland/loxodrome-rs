from loxodrome.rules import AtMost, Length, Measured, nearest_gap, rule

from bench.along.kinds import Stream


@rule("along.one", version=1, limit=AtMost("max_total_mm", Length))
def along_one(stream: Stream) -> Measured:
    """The least gap between two banks."""
    profile = nearest_gap(stream.left, stream.right)
    least = profile.min()
    return Measured(least.value).at(least.at)
