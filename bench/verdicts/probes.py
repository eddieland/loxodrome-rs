"""Run mypy --strict. Each ignore marks an expected diagnostic. Strict mode rejects stale ones."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from loxodrome.rules import AtMost as Limit
from loxodrome.rules import Length, Measured, mm, rule
from loxodrome.rules import Measured as ForComparison

if TYPE_CHECKING:
    from bench.verdicts.surface import AtMost, Result, Skip, reading

from tests.park.kinds import Frame, Pit


@rule("frame.count", version=1, limit=Limit("max_posts"))
def _today(frame: Frame) -> Measured:  # type: ignore[return]
    if frame.knows(Frame.posts):
        return Measured(mm(5))


def _words(flag: bool, max_posts: Limit) -> ForComparison:  # type: ignore[return]
    if flag:
        return ForComparison(mm(5))


def _params(flag: bool, max_posts: AtMost[int], spare: AtMost[int]) -> Result:  # type: ignore[return]
    if flag:
        return reading(mm(5)).at_most(max_posts)  # type: ignore[arg-type]


def _typed_return(pit: Pit) -> Annotated[Length, Limit("max_depth_mm", Length, exact=True)]:
    if pit.depth is None:
        return Skip("no sand")  # type: ignore[return-value]
    return pit.depth


def _unchecked(value: Annotated[AtMost[Length], "inches", 0]) -> Annotated[Length, Limit("max_posts")]:
    return mm(5)


def _generated(depth: Annotated[Length | None, "mm"]) -> Length:
    return depth  # type: ignore[return-value]
