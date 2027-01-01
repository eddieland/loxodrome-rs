from loxodrome.rules import AtMost, Measured, height_above, paired_gap, rule

from bench.along.kinds import Stream


@rule(
    "tilt.sample",
    version=1,
    limit=AtMost(
        "max_tilt_per_thousand", value=0, why="Keep the answer in the report so that the two hosts can compare it."
    ),
    severity="info",
    trial=True,
)
def tilt_sample(stream: Stream) -> Measured:
    """Absolute tilt in parts per thousand at the width readings."""
    rise = height_above(stream.left, stream.right)
    width = paired_gap(stream.left, stream.right)
    worst, at = 0.0, stream.left[0].start()
    for spot in width.readings():
        tilt = abs(rise.at(spot.after).value.part_of(spot.value))
        if tilt > worst:
            worst, at = tilt, spot.at
    return Measured(round(worst * 1000)).at(at)
