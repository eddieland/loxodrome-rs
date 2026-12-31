# The shape of a Python rule

Put the thing first and the numbers after it. The rule measures and the
engine compares. This one goes into `rules/bin_fill.py` in a folder whose
`schema.toml` declares the kind `Bin` with a `level`.

    from loxodrome.rules import AtMost, Example, Length, Result, Skip, check, draw, fails, limit, mm, no_verdict, rule

    from kinds import Bin


    @rule("bin.fill", version=1, severity="warning")
    def bin_fill(
        bin: Bin, max_level_mm: AtMost[Length] = limit(mm(800), round_to=mm(1), why="Leave room to shut the lid.")
    ) -> Result:
        """Is the bin too full?"""
        if bin.open_top:
            return Skip("no lid")
        return check(bin.level <= max_level_mm)


    EXAMPLES = [
        Example("Full", [draw(Bin, "A", [(0, 0)], level=mm(800), open_top=False)]),
        Example("Over", [draw(Bin, "B", [(0, 0)], level=mm(801), open_top=False)], fails("B", mm(801), at=(0, 0))),
        Example("No depth", [draw(Bin, "C", [(0, 0)], open_top=False)], no_verdict("C", "missing_value")),
    ]

| The old check | The rule |
| --- | --- |
| Flags `x > 800` | `max_mm: AtMost[Length]` and `check(x <= max_mm)` |
| Flags `x >= 800` | `full_mm: Below[Length]` and `check(x < full_mm)` |
| Flags `x < 800` | `min_mm: AtLeast[Length]` and `check(x >= min_mm)` |
| Flags `x <= 800` | `low_mm: Above[Length]` and `check(x > low_mm)` |
| Rounds to whole millimetres first | `round_to=mm(1)`, halves away from zero |
| Compares the raw number | `exact=True` |
| Counts | `max_posts: AtMost[int] = limit(2, why="…")` |
| Tests several limits | One parameter each, and one `check(a <= x_mm, b >= y_mm)` |
| Says yes or no | No limit. `Pass()` or `Fail("not signed", at=place)` |
| Passes over a row | `Skip("no lid")` with the reason |
| Has no data for a row | Nothing to write. A missing field gives a gap |
| Cannot decide for another reason | `return Gap("cannot_measure", bin)` |
| Reports several things for one row | `emit(other, lambda: check(…))`, then `return Done()` |
| Compares each two neighbours | `each=pairs(Post, within=m(2))` and two parameters |
| Uses a number that is no limit | `min_run_mm: Length = setting(mm(500), why="…")` |

`and` between comparisons, an `if` on a limit and a `check` that leaves
out a limit are refused. If the old check is itself a loxodrome rule that
returns `Measured`, keep its id, version and examples and follow
<https://github.com/eddieland/loxodrome-rs/blob/main/docs/rewrite-0.2.md>.
