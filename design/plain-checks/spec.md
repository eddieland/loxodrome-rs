# Plain checks

How a Python rule says its verdict in 0.2.0. The owner chose this form. Nothing in the engine or the compiler reads it yet.

```python
@rule(
    "chute.run",
    version=1,
    severity="error",
    exceptions=[When(any_of=[{"staffed": True}, {"has_rail": True}], limits={"max_end_mm": mm(450)})],
)
def chute_run(
    chute: Chute,
    max_start_mm: AtMost[Length] = limit(
        mm(2000), round_to=mm(1), range=(mm(1500), mm(2500)), why="Height of the platform"
    ),
    max_end_mm: AtMost[Length] = limit(mm(300), round_to=mm(1), range=(mm(100), mm(500)), why="One step down"),
    min_run_mm: Length = setting(mm(1000), range=(mm(500), mm(1500)), why="Exclude short steps"),
) -> Result:
    """Both ends of a ride must be low enough."""
    ride = chute.length()
    if ride.rounded("mm") < min_run_mm:
        return Skip("short ride")
    end = height_at(chute, chute.end())
    start = height_at(chute, chute.start())
    return check(start <= max_start_mm, end <= max_end_mm)
```

A count is shorter: `crowded_at: Below[int] = limit(2, why="They climb on both at once")`.
[rules/](rules) has eight more park rules. [words.py](words.py) has every word with its type.

## The words

| Write | Meaning |
| --- | --- |
| `AtMost`, `AtLeast`, `Below`, `Above` of a type | The kind of a limit. Equality passes for the first two and fails for the others |
| `limit(value, why=…)` | A limit. `range=` is optional |
| `exact=True` or `round_to=mm(1)` | How a quantity compares. One of them is required, on a limit only. A count takes neither |
| `setting(value, why=…)` | A number that the rule reads. It takes a `range` and has no comparison |
| `check(start <= max_start_mm, …)` | The comparisons, for the engine to judge together |
| `at_most`, `at_least`, `below`, `above` | The same comparisons in words, reading first: `check(at_most(start, max_start_mm))` |
| `check(…, at=post, beside=place)` | `at` is the pin. Any other keyword names a place to show |
| `check(n <= most, could_grow=Gap(reason, about))` | A lower bound. If more could change the verdict, it is this gap |
| `Pass()`, `Fail("survey missing", at=place)` | Yes or no, without a number or a limit |
| `Skip("short ride")`, `Gap(reason, about)` | Does not concern this thing. The map does not say enough |
| `emit(other, answer, along=place)`, then `return Done()` | One answer for each other thing. Use a `lambda` where a reading may be missing for one of them only |
| `distance(a, b)`, `height_at(line, place)`, `knows_height(line, place)` | A thing drawn as a point stands for its place |

## Settled

- **The first limit of the signature leads a finding**, as today, whatever the order inside `check(…)`.
- **A limit may be passed to a helper** in the same file whose parameter has the type of that limit. See [post_apron.py](rules/post_apron.py).
- **In plain Python a comparison raises** when it is used as yes or no. For that a quantity has to answer `NotImplemented` to a limit.
- **A profile gets the checks for step and range when it loads.** Its bare numbers have the unit that their name ends in, so names keep `_mm`.
- **Numbers in a `.toml` file** stay possible. The signature then says `limit(exact=True)`, or `limit()` for a count.
- **A forbidden band stays as it is today**, until somebody needs a word for it.
- Old rules keep working without a warning.

## What the build refuses

It reads the source and runs nothing. Each message follows its line, as in `line 21: this comparison goes nowhere. Return check(…)`.
Each number is a file in [wrong/](wrong). **[m]** marks what strict mypy reports as well, 20 of the 45.

**A comparison**

1. `and`: `` `and` would drop a comparison. Give check(…) both, with a comma``
2. `or`: `` `or` would drop a comparison, and check(…) needs every comparison to hold``
3. Two signs in a row: `two signs in a row. Give check(…) two comparisons: check(low <= x, x <= high)`
4. In `if`, `while`, `not`, `x if … else y`, `assert`: `a comparison with the limit max_tether_mm is no yes or no. Return check(…) and let the engine decide`
5. On a line of its own: `this comparison goes nowhere. Return check(…)`
6. Kept in a name or passed on: `write this comparison inside check(…)`
7. The wrong sign [m]: `max_tether_mm is AtMost, so compare with <=, not >=`
8. The wrong word [m]: `max_tether_mm is AtMost, so write at_most(…), not at_least(…)`
9. Swapped in a word [m]: `write the reading first and the limit second: at_most(reading, max_tether_mm)`
10. A limit used anywhere else: `max_tether_mm is a limit. Compare a reading with it inside check(…)`

**A check**

11. No comparison with a limit [m]: `check(…) takes comparisons with a limit from the signature, and this is none`
12. Nothing in it [m]: `check(…) needs a comparison`
13. A limit left out: `this check leaves out max_end_mm. Each check needs every limit of its rule`
14. A limit twice: `this check compares with crowded_at twice`
15. `could_grow` with two comparisons: `could_grow takes a check with one comparison`

**An answer**

16. Not returned: `this check(…) is not returned, so nobody sees it`
17. A path without one [m]: `the rule can end here without an answer. Return one on every path`
18. A bare `return` [m]: `this path returns no answer`
19. `Fail` or `Skip` without a reason [m]: `Skip needs its reason as a text: Skip("…")`. mypy accepts an empty text
20. `check`, `Pass` or `Fail` returned beside `emit`: `this rule sends its answers with emit(…), so end it with Done()`
21. `Done()` without `emit`: `Done() says that answers were sent with emit(…), and none were`

**A declaration**

22. Never checked: `max_start_mm is declared and never checked`
23. Never used: `min_run_mm is declared and never used`
24. Assigned again [m]: `max_tether_mm is declared in the signature. Use another name here`
25. No default: `max_tether_mm has no number. Give it a default: limit(…)`
26. A plain default [m]: `crowded_at: write its default as limit(…), with a reason`
27. `setting` for a limit, or the reverse [m]: `crowded_at is a limit, so write limit(…)`
28. No comparison, both, or `exact=False` [m]: `max_tether_mm: say how it compares: exact=True, or round_to=mm(1)`
29. A comparison on a count or a setting [m]: `crowded_at: only a limit on a quantity takes exact or round_to`
30. A step without a unit [m], or of zero: `max_tether_mm: round_to takes a step with a unit, such as mm(1)`
31. Off the step: `max_tether_mm: mm(1500) is no multiple of its step mm(7), so the rounded reading could never equal it`
32. Computed: `max_tether_mm: write the number itself, such as mm(1500). The build reads it without running the file`
33. A quantity without a unit [m]: `max_tether_mm is a Length, so give the number its unit, such as mm(1500)`
34. A count with a unit [m]: `crowded_at is a count, so mm(2) does not fit. Write a bare number`
35. A count that is not whole [m]: `crowded_at is a count, so write a whole number`
36. Another unit than the name: `max_tether_mm is given in m, so its name must end in _m: profiles and reports show the bare number under that name`
37. No reason [m]: `max_tether_mm has no reason. Add why="…"`
38. Outside its range: `max_tether_mm: mm(2500) lies outside its own range`
39. A range backwards: `max_tether_mm: its range runs backwards`
40. A range without units [m]: `max_tether_mm: write its range like its number, such as mm(1000)`
41. An exception for no limit: `an exception names max_exit_mm, and the rule declares no such limit`
42. An exception out of range: `the exception for max_end_mm: mm(550) lies outside its range`
43. Two places: `max_tether_mm has a number here, and there is a .toml file beside the rule. Keep the numbers in one place`
44. No place: `max_tether_mm has no number, here or in a .toml file`
45. A helper with another type [m]: `max_pits is AtMost[int]. Give most in _apron(…) that type to pass it on`

A profile is refused when it loads: `the profile for max_end_mm: mm(550) lies outside its range`, `…: mm(300.5) is no multiple of its step mm(1)`.

**Nobody catches** two readings swapped between their limits, or a direction that is wrong in the signature and in the check. Only examples do.

## TypeScript and Rust

`<=` cannot carry a limit there, so both have the words only, and a sign against a limit is a type error.
[TypeScript](chute_run.ts) declares numbers in one object, whose keys are the names. [Rust](chute_run.rs) has no default values and uses constants.

## Try it

[run.py](run.py) has its command at the top and builds nothing. It turns the nine rules back into today's spelling with [translate.py](translate.py)
and compares examples and reports on release 0.1.0, then tries every wrong rule. The engine still needs `Pass` and `Fail` without a number,
steps other than one unit, and `emit` at a place without a `lambda`.
