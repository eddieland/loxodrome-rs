# What does a rule return?

| Park rule · easy mistake | Today | Change the words | Name the limits in the signature |
| --- | --- | --- | --- |
| [post.tether](../tests/park/rules/post_tether.py) · 1500.3 mm rounds down and passes | `Measured(d).at(p)` | `ForComparison(d).at(p)` | `reading(d).at_most(max_tether_mm).at(p)` |
| [chute.surveys](../tests/park/rules/chute_surveys.py) · 1 means yes | `Measured(0 if known else 1).at(p)` | `ForComparison(0 if known else 1).at(p)` | `Pass() if known else Fail("survey missing").at(p)` |
| [post.load](../tests/park/rules/post_load.py) · two still fit | `Measured(n)` | `ForComparison(n)` | `reading(n).below(crowded_at)` |
| [chute.run](../tests/park/rules/chute_run.py) · two breaches give two findings | `also("max_end_mm", e)` then `Measured(s)` | `compare_also("max_end_mm", e)` then `ForComparison(s)` | `together(reading(s).at_most(max_start_mm), reading(e).at_most(max_end_mm))` |
| [post.pair](../tests/park/rules/post_pair.py) · nothing erases the pairs | `emit(b, Measured(d))` then `Measured.nothing()` | `emit(b, ForComparison(d))` then `FinishEmissions()` | `emit(b, reading(d).at_least(min_apart_mm))` then `FinishEmissions()` |
| [post.depth](../tests/park/rules/post_depth.py) · two known levels prove a pass | `Measured(n).lower_bound(r, f)` | `ForComparison(n).known_minimum(r, f)` | `lower_bound(n, r, f).at_most(max_levels)` |
| [chute.grade](../tests/park/rules/chute_grade.py) · wet stops the rule for everyone | `raise NoVerdict(r, c)` | `return Gap(r, c)` | `return Gap(r, c)` |
| [post.passage](../tests/park/rules/post_passage.py) · two pins give two keys | `Measured(d).at(p).show(beside=q)` | `ForComparison(d).at(p).show(beside=q)` | `reading(d).at_least(min_gap_mm).at(p).show(beside=q)` |

Shortened returns. Only the survey proposal decides yes or no in the rule. For a measurement the engine decides, even inside `emit`. The tether uses the **full** distance. Equality passes for `at_most` and `at_least`, fails for `below` and `above`.

```python
@rule("chute.run", version=1)
def chute_run(
    chute: Chute,
    max_start_mm: Annotated[AtMost[Length], Nearest(mm(1))],
    min_run_mm: Annotated[Length, Input],
    max_end_mm: Annotated[AtMost[Length], Nearest(mm(1))],
) -> Result:
    """Both ends of a ride must be low enough."""
    if chute.geometry.length().rounded("mm") < min_run_mm:
        return Skip("short ride")
    end = chute.geometry.height_at(chute.end())
    start = chute.geometry.height_at(chute.start())
    return together(reading(start).at_most(max_start_mm), reading(end).at_most(max_end_mm))
```

**Why read the end first?** Keep the first missing read. Declaration order puts start first for a tie. At 2001/301 mm with both flags false the engine names start and lists end as an alternative. At 1800/301 with both flags unknown the possible 450 mm allowance leaves a gap. A 999 mm ride leaves no passing key.

**First readings.** [Three fresh agents](../bench/verdicts/trial.txt), one per column, saw the same eight bodies and settings adapted to their spelling, without examples or docs. Wrong outcomes per eight rules **0 / 0 / 0**. Incomplete about which breach leads **1 / 1 / 0**. All three hedged on unknown flags. Each wrote a new two-limit pit rule correctly on the first try (**1/1 each**, judged from source). A tie on outcomes with one reader each tells us little about people.
