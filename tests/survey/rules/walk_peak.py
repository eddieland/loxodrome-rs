from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, heights, is_drawn, mm, no_verdict, rule

from tests.survey.kinds import Walk


@rule("walk.peak", version=1, limit=AtMost("max_peak_mm", Length))
def walk_peak(walk: Walk) -> Measured:
    """Use the separate peak survey until the walk is drawn."""
    if not is_drawn(walk):
        return Measured(walk.recorded_peak)
    peak = heights(walk).max()
    return Measured(peak.value).at(peak.at)


EXAMPLES = [
    Example("Separate survey", [draw(Walk, "W", recorded_peak=mm(900))]),
    Example("Missing pin", [draw(Walk, "W", recorded_peak=mm(901))], no_verdict("W", "missing_value")),
    Example("High end", [draw(Walk, "W", path=[[0, 0, 0], [2, 0, 901]])], fails("W", mm(901), at=(2, 0))),
    Example("Plan only", [draw(Walk, "W", [(0, 0), (2, 0)])], no_verdict("W", "missing_height")),
]
