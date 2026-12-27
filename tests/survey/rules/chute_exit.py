from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from tests.survey.kinds import Chute


@rule("chute.exit", version=1, limit=AtMost("max_exit_um"))
def chute_exit(chute: Chute) -> Measured:
    """Check exit height only on long park slides."""
    run = chute.descent
    if run.length().count("m") > 10:
        return Measured(run.end().height_um())
    return Measured.nothing()


EXAMPLES = [
    Example("Short slide", [draw(Chute, "A", descent=[[0, 0, 1500], [2, 0, 300]])]),
    Example("Long slide", [draw(Chute, "B", descent=[[0, 0, 1500], [12, 0, 300]])], fails("B", 300000, at=(0, 0))),
]
