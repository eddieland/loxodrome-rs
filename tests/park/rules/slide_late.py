from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule

from tests.park.kinds import Slide, how_many, total


def add(lengths: list[Length], length: Length) -> int:
    """Add one more. Gives 1."""
    lengths.append(length)
    return 1


# lox: original def at 13
@rule(
    "slide.late",
    version=1,
    severity="info",
    limit=AtMost("max_total_mm", Length, value=0, why="Every slide shows what it measures"),
)
def slide_late(slide: Slide) -> Measured:
    """A measurement gets a list as it is when the call begins.

    Only the compiler could do it otherwise: Python hands on the list itself, and what stands without square brackets
    is worked out last.
    """
    lengths = [mm(100)]
    first = total(lengths, add(lengths, mm(1000)), False, slide, 0.0)
    last = total(is_twice=False, along=slide, share=0.0, times=add(lengths, mm(20)), lengths=(one for one in lengths))
    return Measured(first + last + mm(how_many([]))).at(slide.start())


EXAMPLES = [
    # 100 and 1000, and then 20 more.
    Example("Each has all", [draw(Slide, "S", [(0, 0), (4, 0)])], fails("S", mm(2220), at=(0, 0))),
    Example("There is none", []),
]
